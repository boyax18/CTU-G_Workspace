/** WF-07 FIN-08 report pagination (pure; no DOM). Every record appears exactly once and nothing is clipped.
 *
 * A report is a sequence of pieces measured at the printed width: a BLOCK (a summary table, kept whole) or a TABLE
 * (a heading and column header, then rows, then an optional totals row). Pages are filled in order. A block that does
 * not fit moves to the next page. A table is split between rows: every continuation repeats its heading and column
 * header, and its totals row stays with the last rows (moving to a new page with the header when needed). Only a single
 * row taller than a whole page is placed alone on a page (it never happens with the bounded field lengths). */

export type Piece =
  | { kind: 'block'; key: string; height: number }
  | { kind: 'table'; key: string; overhead: number; rows: readonly number[]; foot: number };

export type PagePart =
  | { kind: 'block'; key: string }
  | { kind: 'table'; key: string; start: number; end: number; continued: boolean; foot: boolean };

/** Splits measured pieces into pages: ``first`` and ``next`` are the body heights of the first and later pages. */
export function paginate(pieces: readonly Piece[], first: number, next: number): PagePart[][] {
  if (!(first > 0) || !(next > 0)) throw new Error('Invalid page geometry.');
  const pages: PagePart[][] = [[]];
  let remaining = first;
  const current = () => pages[pages.length - 1];
  const fits = (height: number) => height <= remaining + 0.5;
  const newPage = () => { pages.push([]); remaining = next; };
  for (const piece of pieces) {
    if (piece.kind === 'block') {
      if (!fits(piece.height) && current().length) newPage();
      current().push({ kind: 'block', key: piece.key });
      remaining -= piece.height;
      continue;
    }
    let start = 0;
    let continued = false;
    for (;;) {
      const lead = start < piece.rows.length ? piece.rows[start] : piece.foot;
      if (!fits(piece.overhead + lead) && current().length) newPage();
      remaining -= piece.overhead;
      let end = start;
      while (end < piece.rows.length && (fits(piece.rows[end]) || end === start)) {
        remaining -= piece.rows[end];
        end += 1;
      }
      if (end === piece.rows.length && (fits(piece.foot) || end === start)) {
        current().push({ kind: 'table', key: piece.key, start, end, continued, foot: true });
        remaining -= piece.foot;
        break;
      }
      current().push({ kind: 'table', key: piece.key, start, end, continued, foot: false });
      newPage();
      start = end;
      continued = true;
    }
  }
  return pages;
}

/** Every row index of every table, in order, across the pages (for the "no record omitted" check). */
export function placedRows(pages: readonly PagePart[][], key: string): number[] {
  const rows: number[] = [];
  for (const page of pages) {
    for (const part of page) {
      if (part.kind === 'table' && part.key === key) for (let i = part.start; i < part.end; i += 1) rows.push(i);
    }
  }
  return rows;
}
