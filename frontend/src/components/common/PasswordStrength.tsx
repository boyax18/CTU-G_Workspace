import type { PasswordAssessment } from '../../features/auth/passwordPolicy.ts';
import { PASSWORD_LENGTH_HINT } from '../../features/auth/passwordPolicy.ts';

export default function PasswordStrength({ id, assessment }: { id: string; assessment: PasswordAssessment | null }) {
  return (
    <div className="password-strength" data-level={assessment?.level}>
      <div className="password-strength-track" aria-hidden="true">
        <span /><span /><span />
      </div>
      <p id={id} role="status" aria-atomic="true">
        {assessment && <strong>{assessment.level}. </strong>}
        {assessment?.message ?? PASSWORD_LENGTH_HINT}
      </p>
    </div>
  );
}
