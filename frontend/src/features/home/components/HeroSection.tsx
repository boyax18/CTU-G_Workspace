import Button from '../../../components/common/Button';
import { LockIcon } from '../../../components/common/Icons';
import { CAMPUS_NAME, REGISTER_PATH } from '../../../utils/constants';
import { scrollToSection } from '../../../utils/scroll';
import HomeLoginForm from './HomeLoginForm';
import { loginWorkspace } from '../../auth/session';

export default function HeroSection() {
  return (
    <section id="home" className="screen-section scroll-mt-16 relative">
      <div className="public-hero-layout">
        <div className="public-hero-intro min-w-0">
          <p className="pill w-fit rounded-full px-3.5 py-1.5 text-xs font-medium sm:text-sm">
            {CAMPUS_NAME}
          </p>
          <h1 className="fg-strong type-hero mt-5">
            One Campus.
            <br />
            Connected Services.
          </h1>
          <p className="fg-body type-intro mt-4 max-w-lg">
            Access campus services through one centralized system: organizational fees, clearance, academic
            information, and announcements, with access based on your authorized account.
          </p>
          <div className="mt-6 flex w-full flex-col gap-3 sm:w-auto sm:flex-row">
            {REGISTER_PATH && (
              <Button onClick={() => window.location.assign(REGISTER_PATH as string)}>Get Started</Button>
            )}
            <Button variant="secondary" onClick={() => scrollToSection('services')}>Explore Services</Button>
          </div>
          <p className="fg-muted mt-5 flex max-w-lg items-start gap-2 text-xs">
            <LockIcon width={14} height={14} className="mt-0.5 shrink-0" />
            Sign-in is required for personal records. Public pages show general information only.
          </p>
        </div>

        <div className="relative flex min-w-0 justify-center lg:static lg:justify-end">
          <span id="login" className="public-login-anchor" tabIndex={-1} role="group" aria-label="Sign in" />
          <HomeLoginForm
            onSubmit={async ({ schoolId, password }) => {
              await loginWorkspace(schoolId, password);
              window.location.assign('/dashboard');
            }}
          />
        </div>
      </div>
    </section>
  );
}
