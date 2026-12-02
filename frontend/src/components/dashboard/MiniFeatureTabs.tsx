/** Mini-feature buttons (Current, 2 Dec 2026): the Academic Configuration tab design, shared by Enrollment
 * Verification (School Years) and the Account Directory (Student / Instructor).
 *
 * Same classes as AcademicSettingsPanel: the selected button uses `dashboard-primary-link`, the others
 * `dashboard-outline-button border`. WAI-ARIA tabs: one tab stop, ArrowLeft/ArrowRight wrap, Home/End jump,
 * the selection follows focus. Ids: each tab is `${idBase}-tab-${id}` and controls the single panel the caller
 * renders with id `${idBase}-panel` and `aria-labelledby` the selected tab's id.
 *
 * `size="sm"` (MT-03, 2 Dec 2026) is the third navigation level inside a mini-feature (for example School Admin /
 * Ordinary roles / Custom roles under Role assignments): the same states with `text-xs` and no bottom rule.
 */
import { useRef } from 'react';
import type { KeyboardEvent } from 'react';

const ring = 'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[color:var(--db-focus)]';

export interface MiniFeatureTab<T extends string> { id: T; label: string }

export default function MiniFeatureTabs<T extends string>({ label, tabs, selected, onSelect, idBase, size = 'md' }: {
  label: string; tabs: readonly MiniFeatureTab<T>[]; selected: T; onSelect: (id: T) => void; idBase: string; size?: 'md' | 'sm';
}) {
  const refs = useRef<Partial<Record<string, HTMLButtonElement | null>>>({});
  function onKey(event: KeyboardEvent<HTMLDivElement>) {
    const index = tabs.findIndex((t) => t.id === selected);
    const next = event.key === 'ArrowRight' ? (index + 1) % tabs.length
      : event.key === 'ArrowLeft' ? (index - 1 + tabs.length) % tabs.length
        : event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : -1;
    if (next < 0) return;
    event.preventDefault();
    onSelect(tabs[next].id);
    refs.current[tabs[next].id]?.focus();
  }
  return (
    <div role="tablist" aria-label={label} onKeyDown={onKey} className={`flex flex-wrap gap-2 ${size === 'md' ? 'border-b pb-2' : ''}`}>
      {tabs.map((tab) => (
        <button key={tab.id} ref={(node) => { refs.current[tab.id] = node; }} type="button" role="tab" id={`${idBase}-tab-${tab.id}`}
          aria-selected={selected === tab.id} aria-controls={`${idBase}-panel`} tabIndex={selected === tab.id ? 0 : -1}
          onClick={() => onSelect(tab.id)}
          className={`min-h-11 rounded-lg px-3 py-2 ${size === 'md' ? 'text-sm' : 'text-xs'} font-medium transition-colors ${ring} ${selected === tab.id
            ? 'dashboard-primary-link' : 'dashboard-outline-button border'}`}>
          {tab.label}
        </button>
      ))}
    </div>
  );
}
