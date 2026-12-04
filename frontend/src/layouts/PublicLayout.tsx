import { useEffect, useLayoutEffect } from 'react';
import type { ReactNode } from 'react';
import { useSectionPaging } from '../hooks/useSectionPaging';
import { PAGE_SECTION_IDS } from '../utils/constants';
import Navbar from '../components/navigation/Navbar';
import Footer from '../components/navigation/Footer';
import ScrollToTop from '../components/common/ScrollToTop';
import campusImage from '../assets/campus-building.jpg';
import { scrollToSection } from '../utils/scroll';

const NO_SECTIONS: readonly string[] = [];

export default function PublicLayout({ children, home = true }: { children: ReactNode; home?: boolean }) {
  useSectionPaging(home ? PAGE_SECTION_IDS : NO_SECTIONS);
  useLayoutEffect(() => {
    if (!home) return;
    const focusLoginPanel = () => {
      if (window.location.hash === '#login') {
        document.getElementById('login-panel')?.focus({ preventScroll: true });
      }
    };
    // The fragment target is mounted by React, after the initial HTML response.
    if (window.location.hash === '#login') {
      document.getElementById('login')?.scrollIntoView({ block: 'start', behavior: 'instant' });
      focusLoginPanel();
    }
    window.addEventListener('hashchange', focusLoginPanel);
    return () => window.removeEventListener('hashchange', focusLoginPanel);
  }, [home]);
  useEffect(() => {
    if (!home) return;
    const hash = window.location.hash.slice(1);
    if (!PAGE_SECTION_IDS.some((id) => id === hash)) return;
    const frame = requestAnimationFrame(() => scrollToSection(hash));
    return () => cancelAnimationFrame(frame);
  }, [home]);
  return (
    <div className="app-bg relative isolate flex min-h-screen flex-col overflow-x-clip">
      <a href="#public-main" className="skip-link">Skip to main content</a>
      {/* One continuous campus photo behind the whole page, independent of the content */}
      <div aria-hidden className="site-bg">
        <div className="site-bg-photo" style={{ backgroundImage: `url(${campusImage})` }} />
        <div className="site-bg-overlay" />
      </div>
      <Navbar />
      <main id="public-main" className="flex-1" tabIndex={-1}>{children}</main>
      <Footer />
      <ScrollToTop />
    </div>
  );
}
