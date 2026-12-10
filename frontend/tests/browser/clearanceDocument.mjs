// WF-06 CL-03 DEPARTMENTAL CLEARANCE document checks, shared by the synthetic browser tests and the real-stack driver.
//
// Both renderings (the on-screen preview and the printable copy) must show two identical copies of one record with at
// least nine subject rows, the six signatory blocks, the original header, divider and footer, the original geometry
// (210 mm sheet, 4 mm padding, Times New Roman 8.5 pt, columns 13/50/22/15 %) and nothing clipped. The downloaded PDF
// must hold the whole sheet on Legal portrait pages inside 3 mm margins, break only between rows and blocks, and draw
// every recorded signature (the synthetic signatures use a blue ink the design has nowhere else, apart from the logos
// and the rankings footer). Printing must show only the sheet, on the named Legal page box. Every step only reads.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFile, writeFile } from 'node:fs/promises';
import { join } from 'node:path';

// ---- PDF and print checks -------------------------------------------------------------------------------------------

/** Every page of the clearance PDF: its media box, its image placement and its JPEG. */
function pdfPages(bytes) {
  const text = bytes.toString('latin1');
  assert.ok(text.startsWith('%PDF-1.4'), 'a PDF');
  const boxes = [...text.matchAll(/\/Type \/Page \/Parent 2 0 R \/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]/g)].map((m) => [Number(m[1]), Number(m[2])]);
  const places = [...text.matchAll(/q ([\d.]+) 0 0 ([\d.]+) ([\d.]+) ([\d.]+) cm \/Im0 Do Q/g)].map((m) => m.slice(1, 5).map(Number));
  const images = [...text.matchAll(/\/Width (\d+) \/Height (\d+) [^>]*\/Filter \/DCTDecode \/Length (\d+) >>\nstream\n/g)].map((m) => {
    const start = m.index + m[0].length;
    return { width: Number(m[1]), height: Number(m[2]), jpeg: bytes.subarray(start, start + Number(m[3])) };
  });
  const count = Number(/\/Type \/Pages \/Kids \[[^\]]*\] \/Count (\d+)/.exec(text)?.[1]);
  assert.ok(count >= 1 && boxes.length === count && places.length === count && images.length === count, `PDF pages ${count}`);
  return { count, boxes, places, images };
}

/** Geometry of the printable sheet: boxes in CSS px relative to the sheet, for the PDF and print checks. */
function sheetGeometry(page) {
  return page.evaluate(() => {
    const sheet = document.querySelector('.clearance-print-root .ctug-clearance');
    const o = sheet.getBoundingClientRect();
    const box = (e) => { const r = e.getBoundingClientRect(); return [r.left - o.left, r.top - o.top, r.right - o.left, r.bottom - o.top]; };
    const all = (selector) => [...sheet.querySelectorAll(selector)].map(box);
    return { width: o.width, height: o.height, copies: all('.cl-copy'), rows: all('.cl-subjects tbody tr'),
      blocks: all('.cl-hdr, .cl-info, .cl-subjects thead, .cl-sig-block, .cl-divider, .cl-rankings'), tables: all('.cl-subjects'),
      signatures: all('img.cl-sig-img, img.cl-sig-inline'), images: all('img'),
      breaks: [...sheet.querySelectorAll('.cl-hdr, .cl-title, .cl-sem, .cl-info, .cl-subjects thead, .cl-subjects tbody tr, .cl-sigs, .cl-copy, .cl-divider')]
        .map((e) => e.getBoundingClientRect().bottom - o.top) };
  });
}

/** Stacks the PDF page images into one sheet image and measures its ink against the sheet geometry. */
function pdfInk(page, pages, geometry) {
  return page.evaluate(async ({ sources, geometry: g }) => {
    const images = await Promise.all(sources.map(async (src) => { const image = new Image(); image.src = src; await image.decode(); return image; }));
    const width = images[0].naturalWidth;
    const height = images.reduce((sum, image) => sum + image.naturalHeight, 0);
    const canvas = document.createElement('canvas');
    canvas.width = width; canvas.height = height;
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    let y = 0;
    const cuts = [];
    for (const image of images) { ctx.drawImage(image, 0, y); y += image.naturalHeight; cuts.push(y); }
    const pixels = ctx.getImageData(0, 0, width, height).data;
    const scale = width / g.width;
    const px = (rect, pad = 0) => rect.map((v, i) => Math.round(v * scale + (i < 2 ? -pad : pad)));
    const blue = (i) => pixels[i + 2] > 140 && pixels[i] < 90 && pixels[i + 1] < 120;
    const dark = (i) => pixels[i] < 110 && pixels[i + 1] < 110 && pixels[i + 2] < 110;
    const inside = (x, yy, [l, t, r, b]) => x >= l && x < r && yy >= t && yy < b;
    const signatures = g.signatures.map((rect) => px(rect, 6));
    // The logos and the rankings footer have their own blue; signature ink anywhere else is stray.
    const pictures = g.images.map((rect) => px(rect, 6));
    const copies = g.copies.map((rect) => px(rect));
    const sigInk = signatures.map(() => 0), copyInk = copies.map(() => 0);
    let stray = 0;
    for (let yy = 0; yy < height; yy++) {
      for (let x = 0; x < width; x++) {
        const i = (yy * width + x) * 4;
        if (blue(i)) {
          let found = false;
          signatures.forEach((rect, k) => { if (inside(x, yy, rect)) { sigInk[k]++; found = true; } });
          if (!found && !pictures.some((rect) => inside(x, yy, rect))) stray++;
        } else if (dark(i)) copies.forEach((rect, k) => { if (inside(x, yy, rect)) copyInk[k]++; });
      }
    }
    // The right border of each subject table is drawn over its full height: nothing is clipped at the right edge.
    const rightBorders = g.tables.map((rect) => {
      const [, t, r, b] = px(rect);
      let rows = 0;
      for (let yy = t + 2; yy < b - 2; yy++) {
        let hit = false;
        for (let x = Math.max(0, r - 6); x < Math.min(width, r + 2); x++) if (dark((yy * width + x) * 4)) hit = true;
        if (hit) rows++;
      }
      return rows / Math.max(1, b - t - 4);
    });
    return { width, height, scale, cuts: cuts.slice(0, -1).map((c) => c / scale), sigInk, stray, copyInk, rightBorders };
  }, { sources: pages.images.map((image) => `data:image/jpeg;base64,${Buffer.from(image.jpeg).toString('base64')}`), geometry });
}

export const near = (a, b, tolerance, message) => assert.ok(Math.abs(a - b) <= tolerance, `${message}: ${a} vs ${b}`);

/** Waits (up to 5 s) for a condition on the synthetic server's record of requests. */
export async function eventually(condition, describe) {
  for (let waited = 0; waited < 5000; waited += 25) {
    if (condition()) return;
    await new Promise((resolve) => setTimeout(resolve, 25));
  }
  assert.fail(describe());
}

/** Reads the open document viewer: the preview and the printable copy, both copies, rows, images and styles. */
export function readDocument(page) {
  return page.evaluate(() => {
    const read = (selector) => {
      const sheet = document.querySelector(selector);
      if (!sheet) return null;
      const style = getComputedStyle(sheet);
      const copies = [...sheet.querySelectorAll('.cl-copy')];
      const table = copies[0].querySelector('.cl-subjects');
      const heads = [...table.querySelectorAll('thead tr:nth-child(2) th')].map((th) => th.getBoundingClientRect().width);
      const total = table.getBoundingClientRect().width;
      return {
        copies: copies.length, same: copies.every((copy) => copy.innerHTML === copies[0].innerHTML),
        rows: copies.map((copy) => copy.querySelectorAll('.cl-subjects tbody tr').length),
        filled: copies.map((copy) => [...copy.querySelectorAll('.cl-subjects tbody tr')].filter((tr) => tr.cells[0].textContent.trim()).length),
        images: copies.map((copy) => [...copy.querySelectorAll('img.cl-sig-img, img.cl-sig-inline')].filter((img) => img.complete && img.naturalWidth > 0).length),
        roles: copies.map((copy) => [...copy.querySelectorAll('.cl-sig-role')].map((e) => e.textContent)),
        text: sheet.innerText, divider: sheet.querySelector('.cl-divider')?.textContent ?? '',
        logos: [...sheet.querySelectorAll('img.cl-hdr-logo')].filter((img) => img.naturalWidth > 0).length,
        rankings: sheet.querySelector('.cl-rankings img')?.naturalWidth > 0,
        columns: heads.map((w) => Math.round((w / total) * 1000) / 10),
        width: sheet.getBoundingClientRect().width, height: sheet.offsetHeight, padding: style.paddingTop, font: style.fontSize, family: style.fontFamily,
        background: style.backgroundColor, color: style.color,
        // Nothing inside the sheet is cut off or pushed past its edges.
        clipped: [...sheet.querySelectorAll('*')].filter((e) => {
          const s = getComputedStyle(e);
          return (s.overflow !== 'visible' && (e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1));
        }).length,
        outside: [...sheet.querySelectorAll('*')].filter((e) => {
          const r = e.getBoundingClientRect(), o = sheet.getBoundingClientRect();
          return r.width > 0 && (r.left < o.left - 0.5 || r.right > o.right + 0.5);
        }).length,
      };
    };
    return { preview: read('dialog.clearance-viewer .ctug-clearance'), print: read('.clearance-print-root .ctug-clearance') };
  });
}

/** The CL-03 acceptance checks of one completed document with ``count`` subjects (both renderings, PDF and print).
 * ``fingerprint`` (optional object) receives what was rendered, for comparing two renderings of one record: the
 * preview and print text, the download name, the SHA-256 of every PDF page image and the signature and copy ink. */
export async function checkCompletedDocument(page, { count, long = false, label, evidence = null,
  dialog = /^Departmental clearance - 1st Sem, AY 2026–2027/, period = /1st\s+Sem, AY\s+2026–2027/,
  fileName = 'Clearance-DELA-CRUZ-2026001-1st-Sem-2026-2027.pdf', fingerprint = null }) {
  const viewer = page.getByRole('dialog', { name: dialog });
  await viewer.locator('.cl-copy').first().waitFor();
  await page.waitForFunction(() => [...document.querySelectorAll('.clearance-print-root img, dialog.clearance-viewer img')]
    .every((img) => img.complete && img.naturalWidth > 0));
  const signed = count + 6; // every subject and the six signatory blocks
  const rows = Math.max(9, count);
  const { preview, print } = await readDocument(page);
  for (const [where, sheet] of [['preview', preview], ['printable copy', print]]) {
    const at = `${label} ${where}`;
    assert.equal(sheet.copies, 2, `${at}: two stacked copies`);
    assert.ok(sheet.same, `${at}: both copies render the same record`);
    assert.deepEqual(sheet.rows, [rows, rows], `${at}: at least nine rows; more rows extend both copies`);
    assert.deepEqual(sheet.filled, [count, count], at);
    assert.deepEqual(sheet.images, [signed, signed], `${at}: every recorded approval shows its signature`);
    assert.deepEqual(sheet.roles[0], ['ORGANIZATION TREASURER', 'COMPUTER LAB IN-CHARGE', 'CLASS ADVISER', "STUDENT'S SIGNATURE",
      'ORGANIZATION ADVISER', 'DEPARTMENT CHAIRPERSON'], at);
    assert.match(sheet.text, /Republic of the Philippines[\s\S]*CEBU TECHNOLOGICAL UNIVERSITY[\s\S]*GINATILAN CAMPUS[\s\S]*DEPARTMENTAL CLEARANCE/, at);
    assert.match(sheet.text, period, at);
    assert.ok(!/Argao/i.test(sheet.text), `${at}: no Argao contact line`);
    assert.match(sheet.divider, /STUDENT'S COPY/, at);
    assert.equal(sheet.logos, 4, `${at}: both logos on both copies`);
    assert.ok(sheet.rankings, `${at}: rankings footer`);
    for (const [k, expected] of [13, 50, 22, 15].entries()) near(sheet.columns[k], expected, 0.6, `${at} column ${k + 1} %`);
    near(parseFloat(sheet.font), (8.5 * 96) / 72, 0.02, `${at}: Times New Roman 8.5 pt`);
    assert.match(sheet.family, /Times New Roman/, at);
    near(parseFloat(sheet.padding), (4 * 96) / 25.4, 0.05, `${at}: 4 mm padding`);
    assert.deepEqual([sheet.background, sheet.color], ['rgb(255, 255, 255)', 'rgb(0, 0, 0)'], `${at}: white paper`);
    assert.deepEqual([sheet.clipped, sheet.outside], [0, 0], `${at}: nothing clipped or outside the sheet`);
  }
  near(print.width, (210 * 96) / 25.4, 0.05, `${label}: the printable sheet is 210 mm wide`);
  near(preview.height, print.height, 1, `${label}: the preview and the printable copy have the same layout`);

  // Download PDF: Legal portrait pages, 3 mm margins, page breaks only between rows and blocks, every signature drawn.
  const [download] = await Promise.all([page.waitForEvent('download'), viewer.getByRole('button', { name: 'Download PDF' }).click()]);
  if (fileName instanceof RegExp) assert.match(download.suggestedFilename(), fileName, label);
  else assert.equal(download.suggestedFilename(), fileName, label);
  const bytes = await readFile(await download.path());
  const pages = pdfPages(bytes);
  const geometry = await sheetGeometry(page);
  const capacity = (349.6 / 209.9) * geometry.width;
  if (geometry.height <= capacity) assert.equal(pages.count, 1, `${label}: the whole sheet fits one Legal page`);
  else assert.ok(pages.count >= 2, `${label}: a taller sheet continues on more Legal pages`);
  const margin = (3 * 72) / 25.4;
  for (const [k, [w, h]] of pages.boxes.entries()) {
    assert.deepEqual([w, h], [612, 1008], `${label} page ${k + 1}: Legal portrait (8.5 × 14 in)`);
    const [pw, ph, x, y] = pages.places[k];
    near(pw, (209.9 * 72) / 25.4, 0.01, `${label} page ${k + 1}: full content width`);
    assert.ok(x >= margin - 0.01 && x + pw <= 612 - margin + 0.01 && y >= margin - 0.01 && y + ph <= 1008 - margin + 0.01,
      `${label} page ${k + 1}: inside the 3 mm margins`);
    assert.equal(pages.images[k].width, pages.images[0].width, `${label} page ${k + 1}: same width`);
  }
  const ink = await pdfInk(page, pages, geometry);
  near(ink.height / ink.scale, geometry.height, 2, `${label}: the PDF pages hold the whole sheet`);
  for (const cut of ink.cuts) {
    assert.ok(geometry.breaks.some((b) => Math.abs(b - cut) <= 1.5), `${label}: page break at ${cut.toFixed(1)} px is a row or block boundary`);
    for (const [l, t, , b] of [...geometry.rows, ...geometry.blocks]) {
      assert.ok(!(t < cut - 1.5 && b > cut + 1.5), `${label}: no row or block is split by the page break at ${cut.toFixed(1)} px (${l}, ${t}–${b})`);
    }
  }
  assert.equal(ink.stray, 0, `${label}: signature ink appears only on recorded approvals`);
  assert.equal(ink.sigInk.length, signed * 2);
  for (const [k, value] of ink.sigInk.entries()) assert.ok(value > 40, `${label}: signature ${k + 1} drawn in the PDF (${value} px)`);
  assert.ok(ink.rightBorders.every((share) => share > 0.9), `${label}: each table's right border is drawn (${ink.rightBorders})`);
  near(ink.copyInk[1] / ink.copyInk[0], 1, 0.03, `${label}: both copies carry the same ink`);

  // Print: only the sheet prints, on the named Legal page box, at the 209.9 mm content width with nothing clipped.
  const size = page.viewportSize();
  await page.setViewportSize({ width: 793, height: 1000 });
  await page.emulateMedia({ media: 'print' });
  let printed, printPdf;
  try {
    const media = await page.evaluate(() => {
      const root = document.querySelector('.clearance-print-root');
      const rule = [...document.styleSheets].flatMap((sheet) => { try { return [...sheet.cssRules]; } catch { return []; } })
        .flatMap((r) => (r instanceof CSSMediaRule ? [...r.cssRules] : [r])).find((r) => r instanceof CSSPageRule && r.selectorText === 'clearance-legal');
      return { position: getComputedStyle(root).position, page: getComputedStyle(root).page, app: getComputedStyle(document.getElementById('root')).display,
        dialog: getComputedStyle(document.querySelector('dialog.clearance-viewer')).display,
        size: rule?.style.getPropertyValue('size'), margin: rule?.style.getPropertyValue('margin') };
    });
    // Chromium serializes ``legal portrait`` as ``legal`` (portrait is the default); the printed PDF below checks 612 × 1008 pt.
    assert.deepEqual({ ...media, size: media.size.replace(/ portrait$/, '') }, { position: 'static', page: 'clearance-legal', app: 'none',
      dialog: 'none', size: 'legal', margin: '3mm' }, `${label}: only the sheet prints, on Legal portrait with 3 mm margins`);
    printed = (await readDocument(page)).print;
    assert.ok(printed.width <= (209.9 * 96) / 25.4 + 0.5, `${label}: the printed sheet fits the 209.9 mm content width (${printed.width})`);
    assert.deepEqual([printed.clipped, printed.outside, printed.copies, printed.same], [0, 0, 2, true], `${label}: printed sheet whole`);
    assert.deepEqual(printed.rows, [rows, rows], label);
    if (evidence) {
      await writeFile(join(evidence, `${label}-print.png`), await page.locator('.clearance-print-root .ctug-clearance').screenshot({ type: 'png' }));
    }
    // The browser's own print output (Chromium, print media): Legal pages from the named page rule.
    printPdf = (await page.pdf({ preferCSSPageSize: true, printBackground: true })).toString('latin1');
  } finally {
    await page.emulateMedia({ media: 'screen' });
    await page.setViewportSize(size);
  }
  const printBoxes = [...printPdf.matchAll(/\/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]/g)].map((m) => [Math.round(Number(m[1])), Math.round(Number(m[2]))]);
  assert.ok(printBoxes.length >= 1 && printBoxes.every(([w, h]) => w === 612 && h === 1008), `${label}: printed on Legal (${JSON.stringify(printBoxes)})`);
  if (geometry.height > capacity) assert.ok(printBoxes.length >= 2, `${label}: the printed sheet continues on a second page`);
  if (evidence) {
    await writeFile(join(evidence, `${label}-download.pdf`), bytes);
    await writeFile(join(evidence, `${label}-print.pdf`), Buffer.from(printPdf, 'latin1'));
    await writeFile(join(evidence, `${label}-check.json`), `${JSON.stringify({ count, long, pages: pages.count, printPages: printBoxes.length,
      sheet: { width: geometry.width, height: geometry.height, capacity }, cuts: ink.cuts, sigInk: ink.sigInk,
      copyInk: ink.copyInk, rightBorders: ink.rightBorders }, null, 1)}\n`);
  }
  if (fingerprint) {
    Object.assign(fingerprint, { previewText: preview.text, printText: printed.text, fileName: download.suggestedFilename(),
      pageImages: pages.images.map((image) => createHash('sha256').update(image.jpeg).digest('hex')),
      sigInk: ink.sigInk, copyInk: ink.copyInk, pages: pages.count, printPages: printBoxes.length });
  }
  return { pages: pages.count, printPages: printBoxes.length };
}

