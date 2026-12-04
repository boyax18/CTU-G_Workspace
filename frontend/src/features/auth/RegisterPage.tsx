import { useEffect, useMemo, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import Button from '../../components/common/Button';
import Input from '../../components/common/Input';
import PasswordStrength from '../../components/common/PasswordStrength';
import { EyeIcon, EyeOffIcon } from '../../components/common/Icons';
import { ApiError, initializeCSRF } from '../../api/client';
import ApiErrorNotice from '../../components/common/ApiErrorNotice';
import { emptyRegistration, getRegistrationVerification, markRegistrationResumed, submitRegistration, verificationPath } from './registration';
import { validateRegistration } from './registrationValidation';
import { asApiError, clearRegistrationSecrets, registrationRecovery } from './registrationFeedback';
import type { RegistrationData } from './registration';
import RegistrationSchoolInformation from './RegistrationSchoolInformation';
import { assessPassword, PASSWORD_MISMATCH } from './passwordPolicy';

export default function RegisterPage() {
  const [data, setData] = useState<RegistrationData>(() => ({ ...emptyRegistration,
    requested_role: typeof window !== 'undefined' && new URLSearchParams(window.location.search).get('requested_role') === 'Instructor' ? 'Instructor' : 'Student',
  }));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [notice, setNotice] = useState('');
  const [failure, setFailure] = useState<ApiError | null>(null);
  const [needsStatus, setNeedsStatus] = useState(false);
  const [verificationPending, setVerificationPending] = useState(false);
  const [retryWait, setRetryWait] = useState(0);
  const [loading, setLoading] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmation, setShowConfirmation] = useState(false);
  const inFlight = useRef(false);
  const { password, password_confirmation, school_id, email, first_name, last_name } = data;
  const strength = useMemo(() => assessPassword(password, { school_id, email, first_name, last_name }),
    [password, school_id, email, first_name, last_name]);
  const mismatch = Boolean(password_confirmation && password !== password_confirmation);
  const passwordBlocked = Boolean(password && strength.issue) || mismatch;

  useEffect(() => {
    const timer = window.setInterval(() => setRetryWait(wait => Math.max(0, wait - 1)), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const change = (name: keyof RegistrationData, value: string) => {
    setData((current) => ({ ...current, [name]: value }));
    setErrors((current) => ({ ...current, [name]: '', ...(name === 'password' ? { password_confirmation: '' } : {}) }));
    setFailure(null);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (inFlight.current || needsStatus || retryWait > 0) return;
    if (verificationPending) { window.location.assign(verificationPath(data.requested_role)); return; }
    const found = validateRegistration(data, strength);
    setErrors(found);
    setNotice('');
    setFailure(null);
    if (Object.keys(found).length) {
      setFailure(new ApiError('Check the highlighted registration fields.', 400, 'validation_error'));
      document.getElementById(`register-${Object.keys(found)[0]}`)?.focus();
      return;
    }
    inFlight.current = true;
    setLoading(true);
    try {
      const response = await submitRegistration(data);
      setData({ ...emptyRegistration });
      setShowPassword(false);
      setShowConfirmation(false);
      // submitRegistration accepts only these two statuses; anything else throws.
      if (response.status === 'existing_verification') markRegistrationResumed();
      window.location.assign(verificationPath(response.requested_role ?? data.requested_role));
    } catch (error) {
      const problem = asApiError(error, data.requested_role);
      setFailure(problem);
      setErrors(Object.fromEntries(Object.entries(problem.fields).map(([key, values]) => [key, values.join(' ')])));
      if (clearRegistrationSecrets(problem)) {
        setData(current => ({ ...current, password: '', password_confirmation: '' }));
        setShowPassword(false);
        setShowConfirmation(false);
      }
      if (problem.code === 'delivery_failed') setVerificationPending(true);
      if (problem.outcomeUnknown) setNeedsStatus(true);
      if (problem.code === 'throttled') setRetryWait(problem.retryAfter ?? 60);
    } finally {
      inFlight.current = false;
      setLoading(false);
    }
  };

  const recover = async (action: 'security' | 'status') => {
    if (inFlight.current) return;
    inFlight.current = true;
    setLoading(true);
    try {
      if (action === 'security') {
        await initializeCSRF();
        setFailure(null);
        setNotice('Security check refreshed. Review your details and submit again.');
      } else {
        const state = await getRegistrationVerification(data.requested_role);
        setData({ ...emptyRegistration });
        window.location.assign(verificationPath(state.requested_role ?? data.requested_role));
      }
    } catch (error) {
      const problem = asApiError(error, data.requested_role);
      setFailure(action === 'status' && needsStatus && problem.code === 'expired'
        ? new ApiError('We could not confirm whether the earlier registration completed. Its saved verification session is unavailable. Check its status with your School Admin before submitting again.', 410, 'expired', {}, { requestId: problem.requestId, outcomeUnknown: true })
        : problem);
    } finally { inFlight.current = false; setLoading(false); }
  };
  const recovery = failure ? registrationRecovery(failure, 'registration') : null;

  const field = (name: keyof RegistrationData, label: string, maxLength: number | undefined, autoComplete: string, required = false, type = 'text') => {
    const isPassword = type === 'password';
    const visible = name === 'password' ? showPassword : showConfirmation;
    return (
      <Input id={`register-${name}`} name={name} label={`${label}${required ? ' *' : ' (optional)'}`}
        type={isPassword && visible ? 'text' : type}
        value={data[name]} onChange={(event) => change(name, event.target.value)}
        error={errors[name] || (name === 'password_confirmation' && mismatch ? PASSWORD_MISMATCH : undefined)}
        maxLength={maxLength} autoComplete={autoComplete} required={required}
        // The error summary above announces failures once; field errors stay linked.
        announceError={name === 'password_confirmation' && mismatch && !errors[name]}
        aria-describedby={name === 'school_id' ? 'register-credentials-hint' : name === 'password' ? 'register-password-strength' : undefined}
        rightAdornment={isPassword ? (
          <button type="button" aria-label={`${visible ? 'Hide' : 'Show'} ${label.toLowerCase()}`}
            aria-pressed={visible} aria-controls={`register-${name}`}
            onClick={() => name === 'password' ? setShowPassword((current) => !current) : setShowConfirmation((current) => !current)}
            className="icon-btn flex h-8 w-8 items-center justify-center rounded-md focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-500">
            {visible ? <EyeOffIcon /> : <EyeIcon />}
          </button>
        ) : undefined} />
    );
  };

  const sectionHeading = 'fg-strong mb-4 w-full border-b border-[var(--surface-edge)] pb-3 text-sm font-semibold';

  return (
    <section className="public-auth-frame max-w-3xl" aria-labelledby="registration-title">
      <div className="surface-glass public-auth-panel">
        <p className="fg-accent text-xs font-semibold uppercase tracking-widest">CTU-G Workspace</p>
        <h1 id="registration-title" className="fg-strong mt-2 type-auth-heading">Create Account</h1>
        <>
            <p className="fg-muted type-copy mt-2">Create your CTU-G Workspace account. Student and Instructor registrations require administrative approval.</p>
            <p className="fg-muted mt-2 text-xs">Fields marked * are required.</p>
            <form onSubmit={handleSubmit} noValidate className="mt-6 space-y-6" aria-busy={loading}>
              {failure && <ApiErrorNotice error={failure}>
                {recovery === 'security' && <Button type="button" disabled={loading} onClick={() => void recover('security')}>Refresh security check</Button>}
                {(needsStatus || recovery === 'check_status') && <Button type="button" disabled={loading} onClick={() => void recover('status')}>Check registration status</Button>}
                {failure.code === 'conflict' && <div className="space-y-2">
                  <p>Check both your CTU-G ID and email, then try again. If you already submitted an application, wait for its review.</p>
                  <p>Already have an approved account? <a href="/" className="link-accent underline">Sign in</a>.</p>
                </div>}
                {needsStatus && <Button type="button" disabled={loading} onClick={() => { setNeedsStatus(false); setFailure(null); setData(current => ({ ...current, password: '', password_confirmation: '' })); }}>Restart registration</Button>}
              </ApiErrorNotice>}
              {notice && <p role="status" aria-live="polite" className="notice rounded-lg p-3 text-sm">{notice}</p>}
              {retryWait > 0 && <p className="fg-muted text-sm">Try again in {retryWait} seconds.</p>}
              {verificationPending && <p className="fg-body text-sm">Your details are saved temporarily. Proceed to the verification screen to resend the code.</p>}
              {!verificationPending && <fieldset disabled={loading || needsStatus} className="min-w-0 space-y-7">
                <legend className="sr-only">Registration details</legend>
                <div className="sm:max-w-xs">
                  <label htmlFor="register-requested_role" className="fg-body mb-1.5 block text-xs font-medium">Register as</label>
                  <select id="register-requested_role" name="requested_role" required value={data.requested_role}
                    onChange={(event) => change('requested_role', event.target.value)}
                    aria-invalid={!!errors.requested_role} aria-describedby={errors.requested_role ? 'register-role-error' : undefined}
                    className="field w-full rounded-lg px-3 py-2.5 text-sm">
                    <option value="Student">Student</option><option value="Instructor">Instructor</option>
                  </select>
                  {errors.requested_role && <p id="register-role-error" role="alert" className="fg-error mt-1 text-xs">{errors.requested_role}</p>}
                </div>
                <fieldset className="min-w-0">
                  <legend className={sectionHeading}>01 — Login Credentials</legend>
                  <div className="grid gap-4 sm:grid-cols-2">
                    {field('school_id', 'CTU-G ID', 7, 'username', true)}
                    {field('email', 'Email', 150, 'email', true, 'email')}
                    <div>
                      {field('password', 'Password', undefined, 'new-password', true, 'password')}
                      <PasswordStrength id="register-password-strength" assessment={password ? strength : null} />
                    </div>
                    {field('password_confirmation', 'Confirm Password', undefined, 'new-password', true, 'password')}
                  </div>
                  <p id="register-credentials-hint" className="fg-muted mt-3 text-xs leading-relaxed">CTU-G ID must contain 1–7 digits.</p>
                </fieldset>

                <fieldset className="min-w-0">
                  <legend className={sectionHeading}>02 — Personal Information</legend>
                  <div className="grid gap-4 sm:grid-cols-2">
                    {field('first_name', 'First Name', 100, 'given-name', true)}
                    {field('last_name', 'Last Name', 100, 'family-name', true)}
                    {field('middle_name', 'Middle Name', 100, 'additional-name')}
                    {field('suffix', 'Suffix', 20, 'honorific-suffix')}
                  </div>
                </fieldset>

                <RegistrationSchoolInformation role={data.requested_role} />
              </fieldset>}
              <Button type="submit" loading={loading} disabled={needsStatus || retryWait > 0 || (!verificationPending && passwordBlocked)} fullWidth>{loading ? 'Requesting verification…' : 'Proceed Email Verification'}</Button>
              <a href="/" className="link-accent block text-center text-sm">Back to Home</a>
            </form>
        </>
      </div>
    </section>
  );
}
