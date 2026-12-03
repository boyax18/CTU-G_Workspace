import { Component, Suspense } from 'react';
import type { ReactNode } from 'react';

interface Props {
  children: ReactNode;
  dashboard?: boolean;
}

/** Keep a failed route download inside its shell so navigation or a reload can recover it. */
export default class RouteContent extends Component<Props, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    const { children, dashboard } = this.props;
    const frame = dashboard ? 'dashboard-panel dashboard-route-status rounded-2xl border p-5'
      : 'public-auth-frame max-w-xl';
    if (this.state.failed) {
      return (
        <div className={frame}>
          <p role="alert" className={dashboard ? 'dashboard-heading' : 'fg-strong'}>This page could not load.</p>
          <button type="button" onClick={() => window.location.reload()}
            className={dashboard ? 'dashboard-action dashboard-outline-button mt-3' : 'btn btn-outline mt-3'}>
            Reload page
          </button>
        </div>
      );
    }
    return (
      <Suspense fallback={<div className={frame}>
        <p role="status" className={dashboard ? 'dashboard-muted' : 'fg-muted'}>Loading page…</p>
      </div>}>
        {children}
      </Suspense>
    );
  }
}
