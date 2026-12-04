import { createRoot } from 'react-dom/client';
import PasswordStrength from './components/common/PasswordStrength';
import { assessPassword, PASSWORD_MISMATCH } from './features/auth/passwordPolicy';

const mount = document.getElementById('admin-password-meter');
const password = document.querySelector<HTMLInputElement>('#id_new_password1');
const confirmation = document.querySelector<HTMLInputElement>('#id_new_password2');

if (mount && password && confirmation) {
  password.closest('.form-row')?.append(mount);
  mount.hidden = false;
  const meter = createRoot(mount);
  const description = 'admin-password-strength';
  const oldDescription = password.getAttribute('aria-describedby');
  password.setAttribute('aria-describedby', [oldDescription, description].filter(Boolean).join(' '));

  const update = () => {
    const assessment = password.value ? assessPassword(password.value, { school_id: mount.dataset.schoolId, email: mount.dataset.email }) : null;
    password.setCustomValidity(assessment?.issue ? assessment.message : '');
    confirmation.setCustomValidity(confirmation.value && password.value !== confirmation.value ? PASSWORD_MISMATCH : '');
    meter.render(<PasswordStrength id={description} assessment={assessment} />);
  };

  // Django still validates the form, including submissions made without JavaScript.
  password.addEventListener('input', update);
  confirmation.addEventListener('input', update);
  update();
}
