/** WF-07 FIN-08 financial report paper: fixed white 216 × 330 mm pages (the receipt's long bond size) with 12 mm
 * margins, the institutional header of the clearance form (CTU logo, campus, Bagong Pilipinas logo), Times New Roman,
 * and a footer with "Page X of N", the generation time and the responsible account on every page.
 *
 * Every report is rendered from the server's authorized response only. The paper is laid out in two steps: every
 * piece is measured once, unscaled, at the printed width (``ReportMeasure``), then ``paginate`` places whole blocks and
 * table rows on pages, repeating each table's heading and column header on continuation pages. Tables use fixed column
 * widths, so a row has the same height on every page; nothing is clipped and every record appears exactly once. The
 * same pages are previewed, printed and painted into the PDF. */
import { useLayoutEffect, useMemo, useRef } from 'react';
import type { ReactNode } from 'react';
import { createPortal } from 'react-dom';
import ctuLogo from '../../assets/clearance/ctu-logo.png';
import bagongPilipinasLogo from '../../assets/clearance/bagong-pilipinas-logo.png';
import { formatDate, formatDateTime } from '../academic/academicStyles.ts';
import { filterLines, KIND_TEXT, periodText, reportPeso, STATUS_TEXT } from './reportText.ts';
import type { Category, Events, Integrity, Position, Report, Split } from './financialReportsApi.ts';
import { paginate } from './reportPages.ts';
import type { PagePart, Piece } from './reportPages.ts';

const CAMPUS = 'GINATILAN CAMPUS';
/** Body-height safety margin (CSS px) against sub-pixel rounding between measurement and printing. */
const SAFETY = 4;

interface Column { label: string; width: number; num?: boolean }
type PieceDef =
  | { kind: 'block'; key: string; node: ReactNode }
  | { kind: 'table'; key: string; title: string; columns: Column[]; rows: ReactNode[][]; foot?: ReactNode[] };

function Kv({ title, rows, note }: { title: string; rows: [string, ReactNode][]; note?: ReactNode }) {
  return <div className="rpt-piece">
    <h5 className="rpt-h">{title}</h5>
    <table className="rpt-kv"><tbody>{rows.map(([label, value]) => <tr key={label}><th scope="row">{label}</th><td>{value}</td></tr>)}</tbody></table>
    {note && <p className="rpt-note">{note}</p>}
  </div>;
}

const plural = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString('en-PH')} ${n === 1 ? one : many}`;
const splitRows = (split: Split, label: string, one: string): [string, ReactNode][] => [
  [`${label} recorded`, `${reportPeso(split.gross)} (${plural(split.gross_count, one)})`],
  ['Reversed (not counted)', `${reportPeso(split.reversed)} (${plural(split.reversed_count, one)})`],
  [`Net valid ${label.toLowerCase()}`, <strong key="net">{`${reportPeso(split.net)} (${plural(split.net_count, one)})`}</strong>],
];
const eventsText = (events: Events) => `${reportPeso(events.amount)} (${plural(events.count, 'reversal')})`;

function positionBlock(position: Position, key = 'position', title = 'Fee position (current, at generation)'): PieceDef {
  return { kind: 'block', key, node: <Kv title={title} rows={[
    ['Assessed fees', `${reportPeso(position.total_obligations)} (${plural(position.obligation_count, 'obligation')})`],
    ['Amount paid (valid payments)', reportPeso(position.collected)],
    ['Outstanding balance', <strong key="o">{reportPeso(position.outstanding)}</strong>],
    ['Settlement', `Paid ${position.paid_count} · Partial ${position.partial_count} · Unpaid ${position.unpaid_count} · `
      + `No fee ${position.zero_fee_count}`],
    ['Finalized enrollments', `${position.participation_count}${position.missing_obligation_count
      ? ` (${position.missing_obligation_count} without a fee obligation)` : ''}`],
  ]} /> };
}

function integrityBlock(integrity: Integrity): PieceDef {
  return { kind: 'block', key: 'integrity', node: <p className="rpt-piece rpt-note">
    {integrity.consistent ? 'Ledger check: every amount paid matches the valid payment ledger.'
      : `Ledger check: ${plural(integrity.mismatch_count, 'fee obligation')} do not match the valid payment ledger. `
        + 'Report this to the system administrator before relying on these balances.'}</p> };
}

function categoryTable(categories: Category[]): PieceDef {
  return { kind: 'table', key: 'categories', title: 'Expenses by category (valid)',
    columns: [{ label: 'Category', width: 60 }, { label: 'Entries', width: 15, num: true }, { label: 'Amount', width: 25, num: true }],
    rows: categories.map((c) => [c.label, c.count, reportPeso(c.amount)]) };
}

function sectionText(course: string, year: number, section: { short_name: string } | null) {
  return section ? `${course} ${section.short_name}` : `${course} ${year}`;
}

const NOTES = [
  'Activity is dated by business date: payments by their recording time (Philippine time), expenses and revenue by their entry dates.',
  'Entries reversed at any time up to generation are excluded from valid totals; reversals are listed by their own date for information only and are never subtracted twice.',
  'Assessed fees, amounts paid and outstanding balances are the current position at generation time, whatever the dates.',
  'Net cash inflow = collections + other revenue − expenses. It excludes any opening balance and is not cash on hand.',
  'A reversal is an accounting correction, not a cash refund.',
];

function pieces(report: Report): PieceDef[] {
  const defs: PieceDef[] = [];
  const treasurer = !report.redacted;
  switch (report.type) {
    case 'collection': {
      const dated = !!(report.filters.date_from || report.filters.date_to);
      const multi = report.scope.kind !== 'semester';
      defs.push(positionBlock(report.position));
      defs.push({ kind: 'block', key: 'collections', node: <Kv title={dated ? 'Collections in the selected dates' : 'Collections (period to date)'}
        rows={splitRows(report.collections, 'Collections', 'payment')} /> });
      defs.push(integrityBlock(report.integrity));
      defs.push({ kind: 'table', key: 'groups', title: 'By course and class section',
        columns: [...(multi ? [{ label: 'Semester', width: 14 }] : []), { label: 'Course & section', width: multi ? 13 : 18 },
          { label: 'Students', width: 8, num: true }, { label: 'Paid / Partial / Unpaid', width: multi ? 14 : 16 },
          { label: 'Assessed', width: 13, num: true }, { label: 'Paid', width: 13, num: true },
          { label: 'Outstanding', width: 13, num: true }, ...(dated ? [{ label: 'Collected in dates', width: 12, num: true }] : [])],
        rows: report.groups.map((g) => [...(multi ? [g.semester_label] : []), sectionText(g.course_code, g.year_level, g.section),
          g.student_count, `${g.paid_count} / ${g.partial_count} / ${g.unpaid_count}`, reportPeso(g.fee), reportPeso(g.paid),
          reportPeso(g.outstanding), ...(dated ? [reportPeso(g.collected_in_range)] : [])]) });
      if (treasurer && report.records) {
        defs.push({ kind: 'table', key: 'records', title: 'Students',
          columns: [{ label: '#', width: 5, num: true }, { label: 'CTU-G ID', width: 12 }, { label: 'Name', width: 22 },
            { label: 'Course & section', width: 12 }, { label: 'Assessed', width: 11, num: true }, { label: 'Paid', width: 11, num: true },
            { label: 'Balance', width: 11, num: true }, { label: 'Status', width: dated ? 8 : 16 },
            ...(dated ? [{ label: 'Collected in dates', width: 8, num: true }] : [])],
          rows: report.records.map((r, i) => [i + 1, r.student.ctug_id, r.student.full_name ?? '—',
            sectionText(r.course_code, r.year_level, r.section), reportPeso(r.fee), reportPeso(r.paid), reportPeso(r.balance),
            r.zero_fee && r.status === 'Paid' ? 'Paid · no fee' : STATUS_TEXT[r.status] ?? r.status,
            ...(dated ? [reportPeso(r.collected_in_range)] : [])]),
          foot: ['', '', 'Total', '', reportPeso(report.position.total_obligations), reportPeso(report.position.collected),
            reportPeso(report.position.outstanding), '', ...(dated ? [reportPeso(report.collections.net)] : [])] });
      }
      break;
    }
    case 'expenses':
    case 'revenue': {
      const expense = report.type === 'expenses';
      const one = expense ? 'expense' : 'entry';
      defs.push({ kind: 'block', key: 'totals', node: <Kv title={expense ? 'Expenses' : 'Other revenue'} rows={[
        ...splitRows(report.entries, expense ? 'Expenses' : 'Revenue', one),
        ['Reversals posted in these dates', eventsText(report.reversal_events)],
      ]} note={expense ? undefined : 'Other revenue never includes organizational fee payments.'} /> });
      if (report.categories) defs.push(categoryTable(report.categories));
      const cols: Column[] = treasurer
        ? [{ label: 'Date', width: 10 }, { label: 'Reference', width: 15 }, ...(expense ? [{ label: 'Category', width: 11 }] : []),
          { label: expense ? 'Description' : 'Source and description', width: expense ? 22 : 33 },
          { label: 'Amount', width: 11, num: true }, { label: 'Status', width: 18 }, { label: 'Recorded by', width: 13 }]
        : [{ label: 'Date', width: 16 }, { label: 'Reference', width: 24 }, ...(expense ? [{ label: 'Category', width: 18 }] : []),
          { label: 'Amount', width: 16, num: true }, { label: 'Status', width: expense ? 26 : 44 }];
      defs.push({ kind: 'table', key: 'records', title: expense ? 'Expense entries' : 'Revenue entries', columns: cols,
        rows: report.records.map((r) => {
          const status = r.reversal
            ? `Reversed ${r.reversal.reference}, ${formatDate(r.reversal.reversed_on)}${r.reversal.reason ? `: ${r.reversal.reason}` : ''}`
            : `Valid${r.corrects ? ` (corrects ${r.corrects})` : ''}`;
          return treasurer
            ? [formatDate(r.date), r.reference, ...(expense ? [r.category_label] : []),
              expense ? r.description : `${r.source}: ${r.description}`, reportPeso(r.amount), status, r.recorded_by]
            : [formatDate(r.date), r.reference, ...(expense ? [r.category_label] : []), reportPeso(r.amount), status];
        }),
        foot: treasurer ? ['', 'Net valid', ...(expense ? [''] : []), '', reportPeso(report.entries.net), '', '']
          : ['', 'Net valid', ...(expense ? [''] : []), reportPeso(report.entries.net), ''] });
      break;
    }
    case 'transactions': {
      const rows: [string, ReactNode][] = [];
      for (const [key, label, one] of [['collections', 'Collections', 'payment'], ['other_revenue', 'Other revenue', 'entry'],
        ['expenses', 'Expenses', 'expense']] as const) {
        const split = report.activity[key];
        if (!split) continue;
        rows.push([`${label}: recorded`, `${reportPeso(split.gross)} (${plural(split.gross_count, one, one === 'entry' ? 'entries' : undefined)})`],
          [`${label}: reversed (not counted)`, reportPeso(split.reversed)],
          [`${label}: net valid`, <strong key={key}>{reportPeso(split.net)}</strong>],
          [`${label}: reversals posted in these dates`, eventsText(split.reversal_events)]);
      }
      if (report.net_cash_inflow) rows.push(['Net cash inflow (not cash on hand)', <strong key="n">{reportPeso(report.net_cash_inflow.amount)}</strong>]);
      defs.push({ kind: 'block', key: 'totals', node: <Kv title="Totals" rows={rows} /> });
      const cols: Column[] = treasurer
        ? [{ label: 'Date', width: 9 }, { label: 'Entry', width: 9 }, { label: 'Reference', width: 14 }, { label: 'Details', width: 25 },
          { label: 'Receipt', width: 9 }, { label: 'Amount', width: 10, num: true }, { label: 'Status', width: 12 }, { label: 'By', width: 12 }]
        : [{ label: 'Date', width: 13 }, { label: 'Entry', width: 16 }, { label: 'Reference', width: 21 }, { label: 'Category', width: 14 },
          { label: 'Amount', width: 14, num: true }, { label: 'Status', width: 22 }];
      defs.push({ kind: 'table', key: 'records', title: 'Chronological journal', columns: cols,
        rows: report.records.map((r) => {
          const entry = `${r.entry === 'reversal' ? 'Reversal of ' : ''}${KIND_TEXT[r.kind] ?? 'Revenue'}`;
          const status = r.entry === 'reversal' ? `Reverses ${r.original_reference}`
            : r.validity === 'reversed' ? `Reversed by ${r.reversal_reference}` : `Valid${r.corrects ? ` (corrects ${r.corrects})` : ''}`;
          return treasurer
            ? [formatDate(r.date), entry, r.reference, r.details, r.receipt_number ?? '', reportPeso(r.amount), status, r.recorded_by]
            : [formatDate(r.date), entry, r.reference, r.category_label ?? '', reportPeso(r.amount), status];
        }) });
      break;
    }
    case 'summary': {
      const a = report.activity;
      defs.push({ kind: 'table', key: 'activity', title: 'Activity',
        columns: [{ label: 'Source', width: 34 }, { label: 'Recorded', width: 22, num: true }, { label: 'Reversed (not counted)', width: 22, num: true },
          { label: 'Net valid', width: 22, num: true }],
        rows: ([['Collections (organizational fees)', a.collections], ['Other revenue', a.other_revenue], ['Expenses', a.expenses]] as const)
          .map(([label, s]) => [label, reportPeso(s.gross), reportPeso(s.reversed), reportPeso(s.net)]),
        foot: ['Net cash inflow (not cash on hand)', '', '', reportPeso(a.net_cash_inflow.amount)] });
      defs.push({ kind: 'block', key: 'events', node: <Kv title="Reversals posted in these dates (information only)" rows={[
        ['Fee payments', eventsText(report.reversal_events.payments)],
        ['Other revenue', eventsText(report.reversal_events.other_revenue)],
        ['Expenses', eventsText(report.reversal_events.expenses)],
      ]} /> });
      defs.push(categoryTable(report.categories));
      defs.push(positionBlock(report.position));
      defs.push(integrityBlock(report.integrity));
      if (report.periods.length > 1) {
        defs.push({ kind: 'table', key: 'periods', title: 'By semester',
          columns: [{ label: 'Semester', width: 20 }, { label: 'Collections', width: 16, num: true }, { label: 'Other revenue', width: 16, num: true },
            { label: 'Expenses', width: 16, num: true }, { label: 'Net cash inflow', width: 16, num: true }, { label: 'Outstanding', width: 16, num: true }],
          rows: report.periods.map((p) => [p.semester.label, reportPeso(p.collections.net), reportPeso(p.other_revenue.net),
            reportPeso(p.expenses.net), reportPeso(p.net_cash_inflow.amount), reportPeso(p.position.outstanding)]) });
      }
      break;
    }
    case 'student_history': {
      const student = report.filters.student;
      defs.push({ kind: 'block', key: 'student', node: <Kv title="Student" rows={[
        ['Name', student?.full_name ?? '—'], ['CTU-G ID', student?.ctug_id ?? '—'],
        ['Assessed fees', reportPeso(report.position.total_obligations)], ['Amount paid (valid payments)', reportPeso(report.position.collected)],
        ['Outstanding balance', <strong key="o">{reportPeso(report.position.outstanding)}</strong>],
        ['Payments listed', `${reportPeso(report.payments.gross)} recorded, ${reportPeso(report.payments.reversed)} reversed, `
          + `${reportPeso(report.payments.net)} valid`],
      ]} /> });
      defs.push({ kind: 'table', key: 'obligations', title: 'Fee obligations',
        columns: [{ label: 'Semester', width: 26 }, { label: 'Course & section', width: 16 }, { label: 'Assessed', width: 14, num: true },
          { label: 'Paid', width: 14, num: true }, { label: 'Balance', width: 14, num: true }, { label: 'Status', width: 16 }],
        rows: report.obligations.map((o) => [`${o.semester.label}, S.Y. ${o.semester.school_year_label}`,
          sectionText(o.course_code, o.year_level, o.section), reportPeso(o.fee), reportPeso(o.paid), reportPeso(o.balance),
          STATUS_TEXT[o.status] ?? o.status]) });
      defs.push({ kind: 'table', key: 'payments', title: 'Payments and receipts',
        columns: [{ label: 'Semester', width: 13 }, { label: 'Date', width: 10 }, { label: 'Reference', width: 15 },
          { label: 'Receipt no.', width: 11 }, { label: 'Amount', width: 10, num: true }, { label: 'Status', width: 27 },
          { label: 'Processed by', width: 14 }],
        rows: report.obligations.flatMap((o) => o.payments.map((p) => [o.semester.label, formatDate(p.date), p.reference,
          p.receipt_number ?? '', reportPeso(p.amount),
          p.reversal ? `Reversed ${p.reversal.reference}, ${formatDateTime(p.reversal.reversed_at)} by ${p.reversal.reversed_by}: ${p.reversal.reason}`
            : `Valid${p.corrects ? ` (corrects ${p.corrects})` : ''}`, p.processed_by])) });
      defs.push(integrityBlock(report.integrity));
      break;
    }
  }
  defs.push({ kind: 'block', key: 'notes', node: <div className="rpt-piece"><h5 className="rpt-h">Calculation notes</h5>
    <ul className="rpt-notes">{NOTES.map((note) => <li key={note}>{note}</li>)}</ul></div> });
  return defs;
}

function TablePart({ def, start, end, continued, foot }: { def: Extract<PieceDef, { kind: 'table' }>; start: number; end: number;
  continued: boolean; foot: boolean }) {
  const rows = def.rows.slice(start, end);
  return <div className="rpt-piece">
    <h5 className="rpt-h">{def.title}{continued ? ' (continued)' : ''}</h5>
    <table className="rpt-table">
      <colgroup>{def.columns.map((c) => <col key={c.label} style={{ inlineSize: `${c.width}%` }} />)}</colgroup>
      <thead><tr>{def.columns.map((c) => <th key={c.label} scope="col" className={c.num ? 'num' : undefined}>{c.label}</th>)}</tr></thead>
      <tbody>{def.rows.length === 0
        ? <tr><td colSpan={def.columns.length} className="rpt-empty">No records for these filters.</td></tr>
        : rows.map((row, i) => <tr key={start + i}>{row.map((cell, j) => <td key={j} className={def.columns[j]?.num ? 'num' : undefined}>{cell}</td>)}</tr>)}
      </tbody>
      {foot && def.foot && <tfoot><tr>{def.foot.map((cell, j) => <td key={j} className={def.columns[j]?.num ? 'num' : undefined}>{cell}</td>)}</tr></tfoot>}
    </table>
  </div>;
}

function FirstHeader({ report }: { report: Report }) {
  return <header className="rpt-header">
    <div className="rpt-brand">
      <img className="rpt-logo" src={ctuLogo} alt="Cebu Technological University logo" />
      <div className="rpt-brand-text">
        <div>Republic of the Philippines</div>
        <div className="rpt-uni">CEBU TECHNOLOGICAL UNIVERSITY</div>
        <div className="rpt-campus">{CAMPUS}</div>
      </div>
      <img className="rpt-logo" src={bagongPilipinasLogo} alt="Bagong Pilipinas logo" />
    </div>
    <h4 className="rpt-title">{report.title.toUpperCase()}</h4>
    <p className="rpt-period">{periodText(report)}</p>
    <table className="rpt-kv rpt-meta"><tbody>
      <tr><th scope="row">Filters</th><td>{filterLines(report).join(' · ')}</td></tr>
      <tr><th scope="row">Generated</th><td>{formatDateTime(report.generated.at)} by {report.generated.by.full_name}
        {' '}({report.generated.by.ctug_id}), {report.generated.role}</td></tr>
      {report.redacted && <tr><th scope="row">Access</th><td>Read-only monitoring report: no student, receipt, description, reason
        or account details.</td></tr>}
    </tbody></table>
  </header>;
}

function RunningHeader({ report }: { report: Report }) {
  return <header className="rpt-running"><span>{report.title}</span><span>{periodText(report)}</span></header>;
}

function Footer({ report, page, total }: { report: Report; page: number; total: number }) {
  return <footer className="rpt-footer">
    <span>Generated {formatDateTime(report.generated.at)} by {report.generated.by.full_name} ({report.generated.by.ctug_id})</span>
    <span>Page {page} of {total}</span>
  </footer>;
}

function Part({ def, part }: { def: PieceDef; part: PagePart }) {
  if (def.kind === 'block' || part.kind === 'block') return <>{def.kind === 'block' ? def.node : null}</>;
  return <TablePart def={def} start={part.start} end={part.end} continued={part.continued} foot={part.foot} />;
}

export function ReportPages({ report, layout }: { report: Report; layout: PagePart[][] }) {
  const defs = useMemo(() => new Map(pieces(report).map((def) => [def.key, def])), [report]);
  return <>{layout.map((parts, index) => <section key={index} className="rpt-page" aria-label={`Page ${index + 1} of ${layout.length}`}>
    {index === 0 ? <FirstHeader report={report} /> : <RunningHeader report={report} />}
    <div className="rpt-body">{parts.map((part, i) => {
      const def = defs.get(part.key);
      return def ? <Part key={`${part.key}-${i}`} def={def} part={part} /> : null;
    })}</div>
    <Footer report={report} page={index + 1} total={layout.length} />
  </section>)}</>;
}

/** Measures every piece once (unscaled, off-screen, at the printed width) and reports the page layout. Rendered only
 * until the layout for this report is known; ``onLayout`` must be stable (it is an effect dependency). */
export function ReportMeasure({ report, onLayout }: {
  report: Report; onLayout: (report: Report, layout: PagePart[][]) => void;
}) {
  const root = useRef<HTMLDivElement>(null);
  const defs = useMemo(() => pieces(report), [report]);
  useLayoutEffect(() => {
    let cancelled = false;
    (async () => {
      await document.fonts?.ready;
      const node = root.current;
      if (cancelled || !node) return;
      const body = (name: string) => (node.querySelector<HTMLElement>(`[data-skeleton="${name}"] .rpt-body`)?.clientHeight ?? 0) - SAFETY;
      const measured: Piece[] = defs.map((def) => {
        const element = node.querySelector<HTMLElement>(`[data-piece="${def.key}"]`);
        const total = element?.getBoundingClientRect().height ?? 0;
        if (def.kind === 'block' || !element) return { kind: 'block', key: def.key, height: total };
        const rows = def.rows.length
          ? [...element.querySelectorAll<HTMLElement>('tbody > tr')].map((row) => row.getBoundingClientRect().height) : [];
        const foot = element.querySelector('tfoot')?.getBoundingClientRect().height ?? 0;
        const overhead = total - rows.reduce((sum, h) => sum + h, 0) - foot;
        return def.rows.length ? { kind: 'table', key: def.key, overhead, rows, foot }
          : { kind: 'block', key: def.key, height: total };
      });
      const pages = paginate(measured, body('first'), body('next'));
      if (!cancelled) onLayout(report, pages);
    })().catch(() => { /* the viewer keeps showing "Preparing pages…" and offers Close */ });
    return () => { cancelled = true; };
  }, [defs, onLayout, report]);
  return createPortal(<div ref={root} className="report-measure-root" aria-hidden="true">
    <div className="ctug-report">
      <section className="rpt-page" data-skeleton="first"><FirstHeader report={report} /><div className="rpt-body" />
        <Footer report={report} page={1} total={1} /></section>
      <section className="rpt-page" data-skeleton="next"><RunningHeader report={report} /><div className="rpt-body" />
        <Footer report={report} page={1} total={1} /></section>
      <div className="rpt-measure-body">{defs.map((def) => <div key={def.key} data-piece={def.key}>
        {def.kind === 'block' ? def.node : <TablePart def={def} start={0} end={def.rows.length} continued={false} foot />}
      </div>)}</div>
    </div>
  </div>, document.body);
}
