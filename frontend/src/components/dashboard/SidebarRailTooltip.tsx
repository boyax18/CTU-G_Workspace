import { useEffect, useRef, useState } from 'react';
import type { RefObject } from 'react';

const railLink = (target: EventTarget | null) =>
  target instanceof Element ? target.closest<HTMLElement>('[data-rail-tooltip]') : null;

/** The tooltip is outside the scrolling rail so it can extend into the workspace. */
export default function SidebarRailTooltip({ sidebar }: { sidebar: RefObject<HTMLElement | null> }) {
  const [tip, setTip] = useState<{ label: string; top: number } | null>(null);
  const hideTimer = useRef<number | undefined>(undefined);

  useEffect(() => {
    const rail = sidebar.current;
    if (!rail) return;
    const hide = () => {
      window.clearTimeout(hideTimer.current);
      setTip(null);
    };
    const show = (link: HTMLElement | null) => {
      const label = link?.dataset.railTooltip;
      if (!link || !label) return;
      const bounds = link.getBoundingClientRect();
      window.clearTimeout(hideTimer.current);
      setTip({ label, top: bounds.top + bounds.height / 2 });
    };
    const pointerOver = (event: PointerEvent) => {
      const link = railLink(event.target);
      if (event.pointerType !== 'touch' && link !== railLink(event.relatedTarget)) show(link);
    };
    const pointerOut = (event: PointerEvent) => {
      const current = railLink(event.target);
      if (!current || current === railLink(event.relatedTarget) || current === document.activeElement) return;
      hideTimer.current = window.setTimeout(hide, 150);
    };
    const focus = (event: FocusEvent) => show(railLink(event.target));
    const escape = (event: KeyboardEvent) => { if (event.key === 'Escape') hide(); };

    rail.addEventListener('pointerover', pointerOver);
    rail.addEventListener('pointerout', pointerOut);
    rail.addEventListener('focusin', focus);
    rail.addEventListener('focusout', hide);
    rail.addEventListener('scroll', hide);
    window.addEventListener('resize', hide);
    window.addEventListener('keydown', escape);
    return () => {
      rail.removeEventListener('pointerover', pointerOver);
      rail.removeEventListener('pointerout', pointerOut);
      rail.removeEventListener('focusin', focus);
      rail.removeEventListener('focusout', hide);
      rail.removeEventListener('scroll', hide);
      window.removeEventListener('resize', hide);
      window.removeEventListener('keydown', escape);
      window.clearTimeout(hideTimer.current);
    };
  }, [sidebar]);

  return tip && (
    <span role="tooltip" className="dashboard-rail-tooltip" style={{ '--tooltip-top': `${tip.top}px` } as React.CSSProperties}
      onPointerEnter={() => window.clearTimeout(hideTimer.current)}
      onPointerLeave={() => setTip(null)}>
      {tip.label}
    </span>
  );
}
