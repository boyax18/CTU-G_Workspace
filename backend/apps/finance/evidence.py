"""FIN-04/05 supporting evidence: strict, standard-library validation and private storage of one file.

Accepted (decided from the content, never from the declared type or a file name): PNG and JPEG images (receipt
photos, scans) and PDF documents, 1 byte to 2 MiB (``MAX_EVIDENCE_BYTES``). The submitted value is a base64 data
URL whose declared type must agree with the content.

* PNG: signature, IHDR first with 8/16-bit standard colour types, every chunk CRC valid, nothing after IEND.
* JPEG: SOI, well-formed marker segments up to the frame header (SOF), an end-of-image marker after the scan.
* Images: 16 to 10,000 pixels on each side and at most 40 million pixels (a decompression-bomb guard for viewers).
* PDF: a ``%PDF-1.x``/``%PDF-2.0`` header, an ``%%EOF`` trailer near the end, not encrypted, and no active
  content: JavaScript, launch, embedded files, open/additional actions, forms submission, rich media or XFA names
  are refused in the raw file and inside bounded Flate-decoded streams (name escapes such as ``#4A`` are decoded).

Anything else is refused with a fixed reason code; the content is never echoed or logged. Files are stored in the
private ``finance_evidence_files`` row and served only by the authorized ledger services (attachment, no-store,
nosniff, sandbox). Image metadata is kept as uploaded (the file is evidence); the client offers to downscale large
photos, which also drops their metadata.
"""

import base64
import binascii
import hashlib
import re
import struct
import zlib

from django.db import DEFAULT_DB_ALIAS

from .access import FinanceInvalid, FinanceNotFound, FinanceUnavailable
from .models import MAX_EVIDENCE_BYTES, EvidenceType, FinanceEvidence

DB = DEFAULT_DB_ALIAS
MIN_SIDE, MAX_SIDE, MAX_PIXELS = 16, 10_000, 40_000_000
PREFIXES = {"data:image/png;base64,": EvidenceType.PNG, "data:image/jpeg;base64,": EvidenceType.JPEG,
            "data:application/pdf;base64,": EvidenceType.PDF}
MAX_ENCODED = max(map(len, PREFIXES)) + 4 * ((MAX_EVIDENCE_BYTES + 2) // 3)
CONTENT_TYPES = {EvidenceType.PNG: "image/png", EvidenceType.JPEG: "image/jpeg", EvidenceType.PDF: "application/pdf"}
EXTENSIONS = {EvidenceType.PNG: "png", EvidenceType.JPEG: "jpg", EvidenceType.PDF: "pdf"}
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_COLOUR_TYPES = {0, 2, 3, 4, 6}
# Active or embedded PDF content (names compared after #xx decoding).
PDF_FORBIDDEN = frozenset({b"JavaScript", b"JS", b"Launch", b"EmbeddedFile", b"EmbeddedFiles", b"OpenAction", b"AA",
                           b"RichMedia", b"XFA", b"SubmitForm", b"ImportData", b"GoToR", b"GoToE", b"Encrypt",
                           b"Sound", b"Movie"})
PDF_NAME = re.compile(rb"/([^\s/<>\[\]()%{}]+)")
PDF_STREAM = re.compile(rb"stream\r?\n")
MAX_INFLATED = 24 * 1024 * 1024  # total decoded stream bytes inspected per file
MAX_STREAMS = 4000


class EvidenceRejected(ValueError):
    """Fixed reason codes: too_large, unsupported, corrupt, dimensions, active_content."""

    def __init__(self, reason):
        self.reason = reason
        super().__init__("The evidence file was refused.")


# ---- Content validation ---------------------------------------------------------------------------------

def _png(data):
    if len(data) < 8 + 25 + 12:
        raise EvidenceRejected("corrupt")
    position, first, size = len(PNG_SIGNATURE), True, None
    while True:
        if position + 12 > len(data):
            raise EvidenceRejected("corrupt")
        length, kind = struct.unpack(">I4s", data[position:position + 8])
        end = position + 12 + length
        if end > len(data):
            raise EvidenceRejected("corrupt")
        body = data[position + 8:position + 8 + length]
        if zlib.crc32(kind + body) & 0xFFFFFFFF != struct.unpack(">I", data[end - 4:end])[0]:
            raise EvidenceRejected("corrupt")
        if first:
            if kind != b"IHDR" or length != 13:
                raise EvidenceRejected("corrupt")
            width, height, depth, colour, compression, filtering, interlace = struct.unpack(">IIBBBBB", body)
            if (colour not in PNG_COLOUR_TYPES or depth not in (1, 2, 4, 8, 16) or compression or filtering
                    or interlace not in (0, 1)):
                raise EvidenceRejected("unsupported")
            size = (width, height)
            first = False
        position = end
        if kind == b"IEND":
            if position != len(data):
                raise EvidenceRejected("corrupt")
            return size


SOF_MARKERS = frozenset({0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF})


def _jpeg(data):
    if len(data) < 4 or data[:3] != b"\xff\xd8\xff":
        raise EvidenceRejected("corrupt")
    position, size = 2, None
    while position + 4 <= len(data):
        if data[position] != 0xFF:
            raise EvidenceRejected("corrupt")
        marker = data[position + 1]
        if marker == 0xFF:  # fill byte
            position += 1
            continue
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7 or marker == 0x01:
            raise EvidenceRejected("corrupt")  # no standalone markers before the scan
        length = struct.unpack(">H", data[position + 2:position + 4])[0]
        if length < 2 or position + 2 + length > len(data):
            raise EvidenceRejected("corrupt")
        if marker in SOF_MARKERS:
            if length < 8:
                raise EvidenceRejected("corrupt")
            height, width = struct.unpack(">HH", data[position + 5:position + 9])
            size = (width, height)
        if marker == 0xDA:  # start of scan: entropy-coded data follows; an EOI must come after it
            if size is None or data.rfind(b"\xff\xd9") < position + 2 + length:
                raise EvidenceRejected("corrupt")
            return size
        position += 2 + length
    raise EvidenceRejected("corrupt")


def _names(chunk):
    for match in PDF_NAME.finditer(chunk):
        raw = match.group(1)
        try:
            yield re.sub(rb"#([0-9A-Fa-f]{2})", lambda m: bytes([int(m.group(1), 16)]), raw)
        except ValueError:
            yield raw


def _texty(chunk):
    """Dictionaries and object streams are text; image samples are binary and are not inspected for names."""
    sample = chunk[:65536]
    if not sample:
        return False
    binary = sum(1 for byte in sample if byte < 9 or 13 < byte < 32 or byte > 126)
    return binary * 10 <= len(sample)


def _forbidden(chunk):
    return any(name in PDF_FORBIDDEN for name in _names(chunk))


def _pdf(data):
    if not re.match(rb"%PDF-(?:1\.[0-7]|2\.0)", data[:9]):
        raise EvidenceRejected("corrupt")
    if b"%%EOF" not in data[-1024:]:
        raise EvidenceRejected("corrupt")
    outside, position, inflated, streams = [], 0, 0, 0
    while True:
        match = PDF_STREAM.search(data, position)
        if match is None:
            outside.append(data[position:])
            break
        outside.append(data[position:match.start()])
        start = match.end()
        end = data.find(b"endstream", start)
        if end < 0:
            raise EvidenceRejected("corrupt")
        streams += 1
        if streams > MAX_STREAMS:
            raise EvidenceRejected("unsupported")
        decoder = zlib.decompressobj()
        try:
            chunk = decoder.decompress(data[start:end], MAX_INFLATED - inflated + 1)
        except zlib.error:
            chunk = data[start:end] if _texty(data[start:end]) else b""  # uncompressed text, or other filters
        inflated += len(chunk)
        if inflated > MAX_INFLATED:
            raise EvidenceRejected("unsupported")
        if _texty(chunk) and _forbidden(chunk):
            raise EvidenceRejected("active_content")
        position = end + len(b"endstream")
    if _forbidden(b"\n".join(outside)):
        raise EvidenceRejected("active_content")
    return None


def validate(data, declared):
    """(file_type, width, height) of acceptable evidence bytes, or EvidenceRejected."""
    if not data:
        raise EvidenceRejected("corrupt")
    if len(data) > MAX_EVIDENCE_BYTES:
        raise EvidenceRejected("too_large")
    if data.startswith(PNG_SIGNATURE):
        kind, size = EvidenceType.PNG, _png(data)
    elif data.startswith(b"\xff\xd8\xff"):
        kind, size = EvidenceType.JPEG, _jpeg(data)
    elif data.startswith(b"%PDF-"):
        kind, size = EvidenceType.PDF, _pdf(data)
    else:
        raise EvidenceRejected("unsupported")
    if kind != declared:
        raise EvidenceRejected("unsupported")
    if size is not None:
        width, height = size
        if not (MIN_SIDE <= width <= MAX_SIDE and MIN_SIDE <= height <= MAX_SIDE and width * height <= MAX_PIXELS):
            raise EvidenceRejected("dimensions")
        return kind, width, height
    return kind, None, None


def decode(raw, field="evidence"):
    """Optional evidence data URL -> (bytes, type, width, height), or None. Refusals are FinanceInvalid."""
    if raw is None:
        return None
    if type(raw) is not str:
        raise FinanceInvalid({field: "unsupported"})
    if len(raw) > MAX_ENCODED:
        raise FinanceInvalid({field: "too_large"})
    prefix = next((p for p in PREFIXES if raw.startswith(p)), None)
    if prefix is None:
        raise FinanceInvalid({field: "unsupported"})
    try:
        data = base64.b64decode(raw[len(prefix):], validate=True)
    except (binascii.Error, ValueError):
        raise FinanceInvalid({field: "corrupt"}) from None
    try:
        kind, width, height = validate(data, PREFIXES[prefix])
    except EvidenceRejected as exc:
        raise FinanceInvalid({field: exc.reason}) from None
    return data, kind, width, height


# ---- Storage and reads ----------------------------------------------------------------------------------

def store(decoded, auth):
    """Append the validated file (inside the caller's transaction) and return the row."""
    data, kind, width, height = decoded
    return FinanceEvidence.objects.using(DB).create(
        content=data, file_type=kind, byte_size=len(data), sha256=hashlib.sha256(data).hexdigest(), width=width,
        height=height, uploaded_by=auth.account, acting_role_id=auth.acting_role_id)


def summary(evidence_id, file_type, byte_size):
    """Metadata only (never the bytes) for lists and details."""
    if evidence_id is None:
        return None
    return {"evidence_id": evidence_id, "file_type": file_type, "content_type": CONTENT_TYPES[file_type],
            "byte_size": byte_size}


def read(evidence_id):
    """Verified bytes of one evidence file; the caller has already authorized the owning transaction."""
    row = (FinanceEvidence.objects.using(DB).filter(pk=evidence_id)
           .values("content", "file_type", "sha256", "byte_size").first())
    if row is None:
        raise FinanceNotFound()
    data = bytes(row["content"])
    if len(data) != row["byte_size"] or hashlib.sha256(data).hexdigest() != row["sha256"]:
        raise FinanceUnavailable("Evidence failed verification.")
    return data, row["file_type"], row["sha256"]
