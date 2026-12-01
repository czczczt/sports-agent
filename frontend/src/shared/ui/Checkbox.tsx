import type { InputHTMLAttributes, ReactNode } from 'react';
import { useEffect, useRef } from 'react';
import styles from './Checkbox.module.css';
import { Icon } from './Icon';

interface CheckboxProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'type' | 'children'> {
  indeterminate?: boolean;
  children?: ReactNode;
}

export function Checkbox({ indeterminate = false, children, className, disabled, ...rest }: CheckboxProps) {
  const ref = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (ref.current) ref.current.indeterminate = indeterminate;
  }, [indeterminate]);

  return (
    <label
      className={className ? `${styles.root} ${className}` : styles.root}
      data-disabled={disabled || undefined}
    >
      <input ref={ref} type="checkbox" className={styles.input} disabled={disabled} {...rest} />
      <span className={styles.box} aria-hidden="true">
        <Icon name="check" className="icon-sm" />
        <span className={styles.dash} />
      </span>
      {children}
    </label>
  );
}
