import { useCallback, useEffect, useLayoutEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { ThemeContext } from './themeContext';
import type { ResolvedTheme, ThemePreference, VisualStyle } from './themeContext';

const DARK_QUERY = '(prefers-color-scheme: dark)';

function readPreference(): ThemePreference {
  const preference = document.documentElement.dataset.theme;
  return preference === 'light' || preference === 'dark' ? preference : 'system';
}

function storePreference(key: 'ctug-theme' | 'ctug-style', value: ThemePreference | VisualStyle) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // React state keeps the preference usable when browser storage is blocked.
  }
}

function readSystemTheme(): ResolvedTheme {
  return window.matchMedia(DARK_QUERY).matches ? 'dark' : 'light';
}

export default function ThemeProvider({ children }: { children: ReactNode }) {
  const [preference, setPreferenceState] = useState<ThemePreference>(readPreference);
  const [visualStyle, setVisualStyleState] = useState<VisualStyle>(() =>
    document.documentElement.dataset.style === 'solid' ? 'solid' : 'glass');
  const [systemTheme, setSystemTheme] = useState<ResolvedTheme>(readSystemTheme);
  const resolved: ResolvedTheme = preference === 'system' ? systemTheme : preference;

  // Follow the operating system while the preference is "system".
  useEffect(() => {
    const query = window.matchMedia(DARK_QUERY);
    const onChange = () => setSystemTheme(query.matches ? 'dark' : 'light');
    query.addEventListener('change', onChange);
    onChange();
    return () => query.removeEventListener('change', onChange);
  }, []);

  useLayoutEffect(() => {
    const root = document.documentElement;
    const paletteChanged = root.style.colorScheme !== resolved ||
      root.classList.contains('theme-black') !== (preference === 'dark');
    if (paletteChanged) root.classList.add('appearance-changing');
    root.dataset.theme = preference;
    root.classList.toggle('dark', resolved === 'dark');
    // Keep the historical class name for the explicit Midnight Navy appearance.
    root.classList.toggle('theme-black', preference === 'dark');
    root.style.colorScheme = resolved;
    const background = getComputedStyle(root).getPropertyValue('--bg-from').trim();
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', background);
    if (!paletteChanged) return;
    let painted = 0;
    const frame = requestAnimationFrame(() => {
      painted = requestAnimationFrame(() => root.classList.remove('appearance-changing'));
    });
    return () => {
      cancelAnimationFrame(frame);
      cancelAnimationFrame(painted);
      root.classList.remove('appearance-changing');
    };
  }, [resolved, preference]);

  useLayoutEffect(() => {
    document.documentElement.dataset.style = visualStyle;
  }, [visualStyle]);

  const setPreference = useCallback((next: ThemePreference) => {
    setPreferenceState(next);
    storePreference('ctug-theme', next);
  }, []);

  const setVisualStyle = useCallback((next: VisualStyle) => {
    setVisualStyleState(next);
    storePreference('ctug-style', next);
  }, []);

  const value = useMemo(() => ({ preference, resolved, setPreference, visualStyle, setVisualStyle }),
    [preference, resolved, setPreference, visualStyle, setVisualStyle]);
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}
