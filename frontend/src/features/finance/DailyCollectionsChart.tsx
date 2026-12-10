/** WF-07 FIN-03 daily collections: cash collected per campus day, from the payment ledger (FIN-01 Activity).
 * One series, so one hue (the validated FIN-01 meter blue for each mode), no legend: the heading names it. Bars
 * start at zero; the grid and axes are recessive; a hover or focus tooltip gives each day's exact figure, and a table
 * view lists every day with collections. Amounts stay exact strings for display; numbers only size the bars. */
import { useId, useLayoutEffect, useRef, useState } from 'react';
import type { KeyboardEvent, PointerEvent } from 'react';
import type { DailyCollection } from './financialOperationsApi';
import { formatPeso, niceMax } from './financeFormat';

const HEIGHT = 200;
const PAD = { top: 12, right: 8, bottom: 28, left: 64 };
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

function shortDate(iso: string): string {
  const [, month, day] = iso.split('-');
  return `${MONTHS[Number(month) - 1]} ${Number(day)}`;
}

function compactPeso(value: number): string {
  if (value >= 1000) return `₱${(value / 1000).toLocaleString('en-PH', { maximumFractionDigits: 1 })}k`;
  return `₱${value.toLocaleString('en-PH', { maximumFractionDigits: 0 })}`;
}

export default function DailyCollectionsChart({ days }: { days: DailyCollection[] }) {
  const ids = useId();
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [active, setActive] = useState<number | null>(null);
  const hasData = days.some((entry) => entry.count > 0);
  useLayoutEffect(() => {
    const node = box.current;
    if (!node) return;
    const measure = () => setWidth(node.clientWidth);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(node);
    return () => observer.disconnect();
  }, [hasData]);

  const collected = days.filter((entry) => entry.count > 0);
  if (!hasData) {
    return <p className="dashboard-muted text-sm">No cash payments were recorded on these dates.</p>;
  }
  const values = days.map((day) => Number(day.amount));
  const top = niceMax(Math.max(...values));
  const plotW = Math.max(0, width - PAD.left - PAD.right);
  const plotH = HEIGHT - PAD.top - PAD.bottom;
  const slot = days.length ? plotW / days.length : 0;
  const gap = slot >= 6 ? 2 : 0;
  const barW = Math.max(1, slot - gap);
  const y = (value: number) => PAD.top + plotH - (value / top) * plotH;
  const ticks = [0, top / 2, top];
  const labelEvery = Math.max(1, Math.ceil(days.length / Math.max(1, Math.floor(plotW / 64))));
  const day = active === null ? null : days[active];

  function pick(event: PointerEvent<SVGSVGElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    const index = Math.floor((event.clientX - rect.left - PAD.left) / slot);
    setActive(index >= 0 && index < days.length ? index : null);
  }

  function step(event: KeyboardEvent<SVGSVGElement>) {
    const moves: Record<string, number> = { ArrowRight: 1, ArrowLeft: -1, Home: -Infinity, End: Infinity };
    if (!(event.key in moves)) return;
    event.preventDefault();
    const move = moves[event.key];
    setActive((current) => {
      if (move === -Infinity) return 0;
      if (move === Infinity) return days.length - 1;
      return Math.min(days.length - 1, Math.max(0, (current ?? (move > 0 ? -1 : days.length)) + move));
    });
  }

  return <div className="space-y-2">
    <div ref={box} className="finance-chart relative">
      {width > 0 && <svg width={width} height={HEIGHT} role="img" tabIndex={0} aria-describedby={`${ids}-hint`}
        aria-label={`Daily collections, ${shortDate(days[0].date)} to ${shortDate(days[days.length - 1].date)}. Use the arrow keys to read each day, or open the table below.`}
        onPointerMove={pick} onPointerLeave={() => setActive(null)} onKeyDown={step} onBlur={() => setActive(null)}>
        {ticks.map((tick) => <g key={tick}>
          <line className="finance-chart-grid" x1={PAD.left} x2={PAD.left + plotW} y1={y(tick)} y2={y(tick)} />
          <text className="finance-chart-axis" x={PAD.left - 6} y={y(tick)} dy="0.32em" textAnchor="end">{compactPeso(tick)}</text>
        </g>)}
        {days.map((entry, index) => {
          const value = values[index];
          if (!(value > 0)) return null;
          const x = PAD.left + index * slot + gap / 2;
          const h = Math.max(1, (value / top) * plotH);
          const r = Math.min(4, barW / 2, h);
          const base = PAD.top + plotH;
          return <path key={entry.date} className="finance-chart-bar" data-active={active === index || undefined}
            d={`M${x},${base}V${base - h + r}Q${x},${base - h} ${x + r},${base - h}H${x + barW - r}Q${x + barW},${base - h} ${x + barW},${base - h + r}V${base}Z`} />;
        })}
        {days.map((entry, index) => index % labelEvery === 0 && <text key={entry.date} className="finance-chart-axis"
          x={PAD.left + index * slot + slot / 2} y={HEIGHT - 8} textAnchor="middle">{shortDate(entry.date)}</text>)}
        {active !== null && <line className="finance-chart-cursor" x1={PAD.left + active * slot + slot / 2} x2={PAD.left + active * slot + slot / 2}
          y1={PAD.top} y2={PAD.top + plotH} />}
      </svg>}
      {day && active !== null && <div className="finance-chart-tooltip" role="status"
        style={{ insetInlineStart: Math.min(Math.max(0, PAD.left + active * slot + slot / 2 - 80), Math.max(0, width - 160)), insetBlockStart: 0 }}>
        <p className="font-semibold">{shortDate(day.date)}</p>
        <p><span className="type-money">{formatPeso(day.amount)}</span> · {day.count} {day.count === 1 ? 'payment' : 'payments'}</p>
      </div>}
    </div>
    <p id={`${ids}-hint`} className="dashboard-muted text-xs">Cash recorded per day (campus time). Days without payments show no bar.</p>
    <details>
      <summary className="dashboard-accent cursor-pointer text-sm">Show daily figures as a table</summary>
      <table className="mt-2 w-full text-sm">
        <caption className="sr-only">Daily collections (days with payments)</caption>
        <thead><tr className="dashboard-muted text-xs">
          <th scope="col" className="py-1 text-left font-normal">Date</th>
          <th scope="col" className="py-1 text-right font-normal">Payments</th>
          <th scope="col" className="py-1 text-right font-normal">Collected</th>
        </tr></thead>
        <tbody>{collected.map((entry) => <tr key={entry.date}>
          <th scope="row" className="dashboard-heading type-code py-1 text-left font-normal">{entry.date}</th>
          <td className="dashboard-heading py-1 text-right">{entry.count}</td>
          <td className="dashboard-heading type-money py-1 text-right">{formatPeso(entry.amount)}</td>
        </tr>)}</tbody>
      </table>
    </details>
  </div>;
}
