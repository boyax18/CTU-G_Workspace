import { useEffect, useId, useRef, useState } from 'react';
import type { KeyboardEvent } from 'react';
import { useTheme } from '../../hooks/useTheme';
import { CheckIcon, ChevronDownIcon, LayersIcon, MonitorIcon, MoonIcon, SquareIcon, SunIcon } from './Icons';

const colorOptions = [
  { value: 'light', label: 'Light', Icon: SunIcon },
  { value: 'system', label: 'System', Icon: MonitorIcon },
  { value: 'dark', label: 'Dark', Icon: MoonIcon },
] as const;

const styleOptions = [
  { value: 'solid', label: 'Solid', description: 'Clean, opaque surfaces.', Icon: SquareIcon },
  { value: 'glass', label: 'Glass', description: 'Frosted, translucent surfaces.', Icon: LayersIcon },
] as const;

export default function AppearanceControl() {
  const { preference, setPreference, visualStyle, setVisualStyle } = useTheme();
  const [open, setOpen] = useState(false);
  const id = useId();
  const control = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLDivElement>(null);
  const initialFocus = useRef<'current' | 'last'>('current');
  const ThemeIcon = colorOptions.find((option) => option.value === preference)?.Icon ?? MonitorIcon;

  useEffect(() => {
    if (!open) return;
    const first = menu.current?.querySelector<HTMLButtonElement>('[aria-checked="true"]');
    const last = menu.current?.querySelector<HTMLButtonElement>('[role="group"]:last-child button:last-child');
    (initialFocus.current === 'last' ? last : first)?.focus();
    const dismiss = (event: PointerEvent) => {
      if (event.target instanceof Node && !control.current?.contains(event.target)) setOpen(false);
    };
    document.addEventListener('pointerdown', dismiss);
    return () => document.removeEventListener('pointerdown', dismiss);
  }, [open]);

  function onMenuKey(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === 'Escape' || event.key === 'Tab') {
      if (event.key === 'Escape') {
        event.preventDefault();
        event.stopPropagation();
      }
      trigger.current?.focus();
      setOpen(false);
      return;
    }
    const items = Array.from(event.currentTarget.querySelectorAll('button'));
    const index = items.findIndex((item) => item === document.activeElement);
    const direction = event.key === 'ArrowDown' ? 1 : event.key === 'ArrowUp' ? -1 : 0;
    const next = direction ? (index + direction + items.length) % items.length
      : event.key === 'Home' ? 0 : event.key === 'End' ? items.length - 1 : -1;
    if (next < 0) return;
    event.preventDefault();
    items[next]?.focus();
  }

  return (
    <div className="appearance-control" ref={control}
      onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false); }}>
      <button type="button" ref={trigger} aria-label="Appearance" aria-haspopup="menu" aria-expanded={open}
        aria-controls={open ? id : undefined} className="appearance-trigger"
        onClick={() => { initialFocus.current = 'current'; setOpen(!open); }}
        onKeyDown={(event) => {
          if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
          event.preventDefault();
          initialFocus.current = event.key === 'ArrowUp' ? 'last' : 'current';
          setOpen(true);
        }}>
        <ThemeIcon width={18} height={18} />
        <ChevronDownIcon width={13} height={13} />
      </button>
      {open && (
        <div ref={menu} id={id} role="menu" aria-label="Appearance" data-native-scroll
          className="appearance-menu" onKeyDown={onMenuKey}>
          <p className="appearance-title" role="presentation">Appearance</p>
          <div role="group" aria-labelledby={id + '-color'}>
            <p id={id + '-color'} className="appearance-label">Color theme</p>
            {colorOptions.map(({ value, label, Icon }) => (
              <button key={value} type="button" role="menuitemradio" aria-checked={preference === value}
                tabIndex={-1} className="appearance-option" onClick={() => setPreference(value)}>
                <Icon width={16} height={16} />
                <span>{label}</span>
                {preference === value && <CheckIcon width={16} height={16} />}
              </button>
            ))}
          </div>
          <div role="separator" className="appearance-divider" />
          <div role="group" aria-labelledby={id + '-style'}>
            <p id={id + '-style'} className="appearance-label">Visual style</p>
            {styleOptions.map(({ value, label, description, Icon }) => (
              <button key={value} type="button" role="menuitemradio" aria-label={label}
                aria-describedby={id + '-' + value} aria-checked={visualStyle === value} tabIndex={-1}
                className="appearance-option" onClick={() => setVisualStyle(value)}>
                <Icon width={16} height={16} />
                <span>{label}<span id={id + '-' + value} className="appearance-description">{description}</span></span>
                {visualStyle === value && <CheckIcon width={16} height={16} />}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
