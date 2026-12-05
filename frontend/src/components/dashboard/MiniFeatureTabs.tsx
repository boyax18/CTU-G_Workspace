/** Module features may have a real URL. Local category tabs use buttons and an underline. */
import { useRef } from 'react';
import type { KeyboardEvent, MouseEvent } from 'react';

const ring = 'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[color:var(--db-focus)]';

export interface MiniFeatureTab<T extends string> { id: T; label: string }

export default function MiniFeatureTabs<T extends string>({ label, tabs, selected, onSelect, idBase, size = 'md', hrefFor }: {
  label: string; tabs: readonly MiniFeatureTab<T>[]; selected: T; onSelect: (id: T) => void; idBase: string; size?: 'md' | 'sm';
  hrefFor?: (id: T) => string;
}) {
  const refs = useRef<Partial<Record<string, HTMLElement | null>>>({});
  function onKey(event: KeyboardEvent<HTMLDivElement>) {
    const index = tabs.findIndex((t) => t.id === selected);
    if (event.key === ' ' && hrefFor && index >= 0) {
      event.preventDefault();
      onSelect(tabs[index].id);
      return;
    }
    const next = event.key === 'ArrowRight' ? (index + 1) % tabs.length
      : event.key === 'ArrowLeft' ? (index - 1 + tabs.length) % tabs.length
        : event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : -1;
    if (next < 0) return;
    event.preventDefault();
    onSelect(tabs[next].id);
    refs.current[tabs[next].id]?.focus();
  }
  const select = (event: MouseEvent, id: T) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    onSelect(id);
  };
  return (
    <div role="tablist" aria-label={label} onKeyDown={onKey}
      className={`dashboard-feature-tabs ${size === 'sm' ? 'dashboard-category-tabs' : ''}`}>
      {tabs.map((tab) => {
        const attributes = {
          ref: (node: HTMLElement | null) => { refs.current[tab.id] = node; },
          role: 'tab', id: `${idBase}-tab-${tab.id}`,
          'aria-selected': selected === tab.id, 'aria-controls': `${idBase}-panel`,
          tabIndex: selected === tab.id ? 0 : -1, onClick: (event: MouseEvent) => select(event, tab.id),
          className: `dashboard-feature-tab ${ring}`,
        };
        return hrefFor
          ? <a key={tab.id} {...attributes} href={hrefFor(tab.id)}>{tab.label}</a>
          : <button key={tab.id} {...attributes} type="button">{tab.label}</button>;
      })}
    </div>
  );
}
