// WF-07 FIN-06 receipt validity checks, shared by the synthetic browser tests and the real-stack driver.
//
// A reversed payment's receipt must carry the REVERSED mark on each copy in every rendering (the on-screen preview,
// the printed copy and the downloaded PDF), while its stored snapshot (receipt number, fields) stays as issued. A valid
// receipt must show the original design with no mark. The PDF holds one painted JPEG; it is decoded in the page and
// its strong-red pixels are counted inside the mark and everywhere else (the receipt number is the design's only
// other red, and the signature ink is reddish), so an unmarked copy or an extra marking is caught.
import assert from 'node:assert/strict';
import { readFile, writeFile } from 'node:fs/promises';
import { join } from 'node:path';

const RED = 'rgb(204, 0, 0)';
const NOT_VALID = 'Not valid for the current settlement';

/** The single JPEG image the receipt PDF holds (an image XObject with DCTDecode). */
export function pdfJpeg(bytes) {
  const text = bytes.toString('latin1');
  const head = /\/Width (\d+) \/Height (\d+) [^>]*\/Filter \/DCTDecode \/Length (\d+) >>\nstream\n/.exec(text);
  assert.ok(head, 'The PDF holds no JPEG image.');
  const start = head.index + head[0].length;
  return { width: Number(head[1]), height: Number(head[2]), jpeg: bytes.subarray(start, start + Number(head[3])) };
}

/** The mark on each copy of the preview and of the printable copy, under the page's current media. */
export function receiptMarks(page) {
  return page.evaluate(() => {
    const read = (selector) => [...document.querySelectorAll(`${selector} .receipt-paper`)].map((paper) => {
      const marks = paper.querySelectorAll('.rp-reversed');
      const mark = marks[0];
      const style = mark ? getComputedStyle(mark) : null;
      return {
        copy: paper.dataset.copy, marks: marks.length, number: paper.querySelector('.rp-receipt-number')?.textContent,
        lines: mark ? [...mark.children].map((line) => line.textContent) : [],
        color: style?.color, border: style ? `${style.borderTopWidth} ${style.borderTopStyle} ${style.borderTopColor}` : null,
        transform: style?.transform, opacity: style?.opacity, shown: style ? style.display !== 'none' && style.visibility === 'visible' : false,
        rendered: mark ? mark.getBoundingClientRect().height > 0 : false,
      };
    });
    return { viewer: read('dialog.receipt-viewer .ssg-receipt'), print: read('.receipt-print-root .ssg-receipt') };
  });
}

/** Strong-red pixels of an image of the printable receipt, per mark and outside the places the design puts red. */
function inkReport(page, src) {
  return page.evaluate(async (source) => {
    const root = document.querySelector('.receipt-print-root .ssg-receipt');
    const origin = root.getBoundingClientRect();
    const image = new Image();
    image.src = source;
    await image.decode();
    const width = image.naturalWidth, height = image.naturalHeight;
    const scale = width / origin.width;
    const canvas = document.createElement('canvas');
    canvas.width = width; canvas.height = height;
    const context = canvas.getContext('2d', { willReadFrequently: true });
    context.drawImage(image, 0, 0);
    const pixels = context.getImageData(0, 0, width, height).data;
    const box = (element, pad = 0) => {
      const r = element.getBoundingClientRect();
      return [(r.left - origin.left - pad) * scale, (r.top - origin.top - pad) * scale,
        (r.right - origin.left + pad) * scale, (r.bottom - origin.top + pad) * scale];
    };
    const papers = [...root.querySelectorAll('.receipt-paper')];
    const stamps = papers.map((paper) => paper.querySelector('.rp-reversed')).filter(Boolean).map((element) => box(element));
    const words = [...root.querySelectorAll('.rp-reversed-mark')].map((element) => box(element));
    // JPEG chroma is subsampled: allow a few pixels of bleed around the design's red and the signature image.
    const allowed = [...root.querySelectorAll('.rp-reversed, .rp-receipt-number, img.rp-sig-image')].map((element) => box(element, 6));
    const inside = (x, y, [l, t, r, b]) => x >= l && x < r && y >= t && y < b;
    const stampInk = stamps.map(() => 0), wordInk = words.map(() => 0);
    let stray = 0;
    for (let y = 0; y < height; y++) {
      for (let x = 0; x < width; x++) {
        const i = (y * width + x) * 4;
        if (!(pixels[i] > 150 && pixels[i + 1] < 90 && pixels[i + 2] < 90)) continue;
        stamps.forEach((rect, k) => { if (inside(x, y, rect)) stampInk[k]++; });
        words.forEach((rect, k) => { if (inside(x, y, rect)) wordInk[k]++; });
        if (!allowed.some((rect) => inside(x, y, rect))) stray++;
      }
    }
    // Each copy's own mark sits inside that copy, below the last field and beside (never over) the signature block.
    const placed = papers.map((paper) => {
      const mark = paper.querySelector('.rp-reversed');
      if (!mark) return null;
      const p = paper.getBoundingClientRect(), m = mark.getBoundingClientRect();
      const field = [...paper.querySelectorAll('.rp-field')].at(-1).getBoundingClientRect();
      const signature = paper.querySelector('.rp-sig-block').getBoundingClientRect();
      return m.top >= field.bottom && m.bottom <= p.bottom && m.left >= p.left && m.right <= signature.left
        && m.top < signature.bottom && m.bottom > signature.top;
    });
    // Each copy's height, to show that the mark moves nothing (compare a reversed receipt with a valid one).
    const copies = papers.map((paper) => Math.round(paper.getBoundingClientRect().height * 100) / 100);
    return { size: [width, height], scale: Math.round(scale * 1000) / 1000, stampInk, wordInk, stray, placed, copies };
  }, src);
}

function expectMarks(copies, where, expected) {
  assert.deepEqual(copies.map((copy) => copy.copy), ['treasurer', 'owner'], `${where}: both copies`);
  for (const copy of copies) {
    assert.equal(copy.number, expected.number, `${where} ${copy.copy}: the stored receipt number is unchanged`);
    if (!expected.reversal) {
      assert.equal(copy.marks, 0, `${where} ${copy.copy}: a valid receipt has no mark`);
      continue;
    }
    assert.equal(copy.marks, 1, `${where} ${copy.copy}: one REVERSED mark`);
    assert.equal(copy.lines.length, 4, where);
    assert.equal(copy.lines[0], 'REVERSED', where);
    assert.match(copy.lines[1], new RegExp(`^Reversal ${expected.reversal.source ?? expected.reversal}$`), where);
    assert.match(copy.lines[2], /^on \S.*\d{4}/, where);
    assert.equal(copy.lines[3], NOT_VALID, where);
    assert.deepEqual([copy.color, copy.border, copy.transform, copy.opacity, copy.shown, copy.rendered],
      [RED, `2px solid ${RED}`, 'none', '1', true, true], `${where} ${copy.copy}: solid, unrotated, opaque red mark`);
  }
}

function expectInk(report, where, reversed) {
  assert.equal(report.stray, 0, `${where}: no red outside the receipt number${reversed ? ' and the REVERSED marks' : ''}`);
  if (!reversed) {
    assert.deepEqual([report.stampInk, report.wordInk], [[], []], `${where}: a valid receipt has no mark`);
    return;
  }
  assert.equal(report.stampInk.length, 2, `${where}: a mark on each copy`);
  assert.deepEqual(report.placed, [true, true], `${where}: each mark inside its own copy, beside the signature block`);
  for (const [k, ink] of report.wordInk.entries()) {
    const floor = 200 * report.scale * report.scale;
    assert.ok(ink > floor, `${where} copy ${k + 1}: REVERSED is drawn (${ink} red pixels, floor ${floor})`);
    assert.ok(report.stampInk[k] > ink * 1.5, `${where} copy ${k + 1}: the red border and details are drawn`);
  }
}

/**
 * Checks one open receipt viewer in all three renderings. ``reversal`` is the reversal reference (a string or a
 * RegExp) for a reversed receipt, or null for a valid one. Every step only reads: nothing is recorded or issued.
 */
export async function checkReceiptValidity(page, viewer, { number, reversal, evidence = null, label = 'receipt' }) {
  await viewer.locator('.rp-receipt-number').first().waitFor();
  const where = `${label} ${number}`;
  const screen = await receiptMarks(page);
  expectMarks(screen.viewer, `${where} preview`, { number, reversal });
  expectMarks(screen.print, `${where} printable copy`, { number, reversal });

  const [download] = await Promise.all([page.waitForEvent('download'), viewer.getByRole('button', { name: 'Download PDF' }).click()]);
  const bytes = await readFile(await download.path());
  assert.ok(bytes.toString('latin1').startsWith('%PDF-1.4'), `${where}: a PDF`);
  const { width, height, jpeg } = pdfJpeg(bytes);
  assert.ok(width === 1860 && height > 2000, `${where}: PDF image ${width} × ${height}`);
  const pdf = await inkReport(page, `data:image/jpeg;base64,${jpeg.toString('base64')}`);
  assert.deepEqual(pdf.size, [width, height]);
  expectInk(pdf, `${where} PDF`, !!reversal);

  await page.emulateMedia({ media: 'print' });
  let printed;
  try {
    const media = await receiptMarks(page);
    expectMarks(media.print, `${where} print media`, { number, reversal });
    assert.ok(await page.evaluate(() => getComputedStyle(document.querySelector('.receipt-print-root')).position === 'static'
      && getComputedStyle(document.getElementById('root')).display === 'none'), `${where}: only the receipt prints`);
    const shot = await page.locator('.receipt-print-root .ssg-receipt').screenshot({ type: 'png', animations: 'disabled' });
    printed = await inkReport(page, `data:image/png;base64,${shot.toString('base64')}`);
    expectInk(printed, `${where} print`, !!reversal);
    if (evidence) {
      await writeFile(join(evidence, `${label}-print.png`), shot);
      if (page.context().browser()?.browserType().name() === 'chromium') {
        await page.pdf({ path: join(evidence, `${label}-print.pdf`), preferCSSPageSize: true, printBackground: true }).catch(() => undefined);
      }
    }
  } finally {
    await page.emulateMedia({ media: 'screen' });
  }
  if (evidence) {
    await writeFile(join(evidence, `${label}-download.pdf`), bytes);
    await writeFile(join(evidence, `${label}-download-image.jpg`), jpeg);
    await writeFile(join(evidence, `${label}-ink.json`), `${JSON.stringify({ number, reversed: !!reversal, pdf, print: printed }, null, 1)}\n`);
  }
  return { pdf, printed };
}
