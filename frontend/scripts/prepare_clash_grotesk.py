"""Provision the original Fontshare webfont for this workspace's own use."""

from io import BytesIO
from pathlib import Path
from sys import argv
from urllib.request import urlopen
from zipfile import ZipFile


FRONTEND = Path(__file__).resolve().parents[1]
SOURCE = "https://api.fontshare.com/v2/fonts/download/clash-grotesk"
FONT_FILE = "ClashGrotesk-Variable.woff2"
ARCHIVE_ROOT = "ClashGrotesk_Complete"


def main():
    if len(argv) > 2:
        raise SystemExit("Usage: python scripts/prepare_clash_grotesk.py [official-download.zip]")

    if len(argv) == 2:
        archive_bytes = Path(argv[1]).read_bytes()
    else:
        with urlopen(SOURCE, timeout=30) as response:
            archive_bytes = response.read()

    with ZipFile(BytesIO(archive_bytes)) as archive:
        font = archive.read(f"{ARCHIVE_ROOT}/Fonts/WEB/fonts/{FONT_FILE}")
        license_notice = archive.read(f"{ARCHIVE_ROOT}/License/FFL.txt")
    if not font.startswith(b"wOF2") or b"ITF Free Font License" not in license_notice:
        raise SystemExit("Expected the unmodified WOFF2 and FFL notice from Fontshare.")

    font_path = FRONTEND / "src/assets/fonts" / FONT_FILE
    license_path = FRONTEND / "public/fonts/ClashGrotesk-FFL.txt"
    font_path.parent.mkdir(parents=True, exist_ok=True)
    license_path.parent.mkdir(parents=True, exist_ok=True)
    font_path.write_bytes(font)
    license_path.write_bytes(license_notice)
    print(f"Provisioned {FONT_FILE} and its license notice.")


if __name__ == "__main__":
    main()
