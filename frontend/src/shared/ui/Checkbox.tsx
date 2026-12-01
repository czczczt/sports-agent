import type { InputHTMLAttributes, ReactNode } from 'react';
import { forwardRef, useEffect, useRef } from 'react';
import styles from './Checkbox.module.css';
import { Icon } from './Icon';

interface CheckboxProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'type' | 'children'> {
  indeterminate?: boolean;
  children?: ReactNode;
}

export const Checkbox = forwardRef<HTMLInputElement, CheckboxProps>(function Checkbox(
  { indeterminate = false, children, className, disabled, ...rest },
  forwarded,
) {
  const ref = useRef<HTMLInputElement | null>(null);

  const setRef = (el: HTMLInputElement | null) => {
    ref.current = el;
    if (typeof forwarded === 'function') forwarded(el);
    else if (forwarded) forwarded.current = el;
  };

  useEffect(() => {
    if (ref.current) ref.current.indeterminate = indeterminate;
  }, [indeterminate]);

  return (
    <label
      className={className ? `${styles.root} ${className}` : styles.root}
      data-disabled={disabled || undefined}
    >
      <input ref={setRef} type="checkbox" className={styles.input} disabled={disabled} {...rest} />
      <span className={styles.box} aria-hidden="true">
        <Icon name="check" className="icon-sm" />
        <span className={styles.dash} />
      </span>
      {children}
    </label>
  );
});
