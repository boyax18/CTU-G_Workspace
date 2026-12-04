const behavior = (): ScrollBehavior =>
  window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';

export function scrollToSection(id: string): void {
  if (window.location.pathname !== '/') {
    window.location.assign(`/#${encodeURIComponent(id)}`);
    return;
  }
  if (id === 'home') {
    window.scrollTo({ top: 0, behavior: behavior() });
    return;
  }
  const el = document.getElementById(id);
  if (!el) return;
  const offset = parseFloat(getComputedStyle(el).scrollMarginTop) || 0; // keeps the section clear of the sticky navbar
  window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - offset, behavior: behavior() });
}

/** Move keyboard focus only when the user chooses Sign In on this page. */
export function focusLoginForm(): void {
  if (window.location.pathname !== '/') {
    window.location.assign('/#login');
    return;
  }
  const panel = document.getElementById('login-panel');
  const field = document.getElementById('school-id');
  document.getElementById('login')?.scrollIntoView({ block: 'start', behavior: behavior() });
  (field && !field.closest('[inert]') ? field : panel)?.focus({ preventScroll: true });
}
