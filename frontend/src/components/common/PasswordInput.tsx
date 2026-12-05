import { useState } from 'react';
import type { ComponentPropsWithoutRef } from 'react';
import { EyeIcon, EyeOffIcon } from './Icons';
import Input from './Input';

type PasswordInputProps = Omit<ComponentPropsWithoutRef<typeof Input>, 'type' | 'value' | 'rightAdornment'> & { value: string };

export default function PasswordInput({ id, label, value, disabled, className = '', ...props }: PasswordInputProps) {
  const filled = value.length > 0;
  const [visibility, setVisibility] = useState({ filled, shown: false });

  // Clearing a credential also clears its reveal state, including after a failed submission.
  if (visibility.filled !== filled || (disabled && visibility.shown)) {
    setVisibility({ filled, shown: filled && !disabled && visibility.shown });
  }

  const { shown } = visibility;
  const fieldName = label.replace(/ \*$/, '').toLowerCase();
  const Icon = shown ? EyeOffIcon : EyeIcon;

  return (
    <Input {...props} id={id} label={label} value={value} disabled={disabled} type={shown ? 'text' : 'password'}
      className={`field-with-password-toggle ${className}`}
      rightAdornment={
        <button type="button" aria-label={`${shown ? 'Hide' : 'Show'} ${fieldName}`}
          aria-pressed={shown} aria-controls={id} disabled={disabled}
          onClick={() => setVisibility(current => ({ ...current, shown: !current.shown }))}
          className="password-toggle flex size-8 items-center justify-center rounded-md">
          <Icon width={18} height={18} />
        </button>
      } />
  );
}
