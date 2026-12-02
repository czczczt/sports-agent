import { useId, type ReactNode } from 'react';
import styles from './FormField.module.css';

interface FormFieldProps {
  label: ReactNode;
  hint?: ReactNode;
  error?: ReactNode;
  className?: string;
  children: (props: { id: string; 'aria-describedby'?: string; 'aria-invalid'?: true }) => ReactNode;
}

export function FormField({ label, hint, error, className, children }: FormFieldProps): React.JSX.Element {
  const id = useId();
  const noteId = `${id}-note`;
  const note = error ?? hint;
  return (
    <div className={[styles.field, className ?? ''].join(' ')}>
      <label htmlFor={id} className={styles.label}>
        {label}
      </label>
      {children({
        id,
        'aria-describedby': note ? noteId : undefined,
        'aria-invalid': error ? true : undefined,
      })}
      <div className={[styles.note, error ? styles.error : ''].join(' ')}>
        {note && (
          <span id={noteId} role={error ? 'alert' : undefined}>
            {note}
          </span>
        )}
      </div>
    </div>
  );
}

interface FormRowProps {
  columns?: number;
  className?: string;
  children: ReactNode;
}

export function FormRow({ columns, className, children }: FormRowProps): React.JSX.Element {
  return (
    <div
      className={[styles.row, className ?? ''].join(' ')}
      style={columns ? { gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` } : undefined}
    >
      {children}
    </div>
  );
}
