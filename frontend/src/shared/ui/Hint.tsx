import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Icon } from './Icon';
import styles from './Hint.module.css';

interface HintProps {
  label: string;
  storageKey: string;
  href?: string;
  linkLabel?: string;
  children: ReactNode;
}

const readSeen = (key: string): boolean => {
  try {
    return window.localStorage.getItem(key) === '1';
  } catch {
    return false;
  }
};

const writeSeen = (key: string): void => {
  try {
    window.localStorage.setItem(key, '1');
  } catch {
    return;
  }
};

export function Hint({ label, storageKey, href, linkLabel, children }: HintProps): React.JSX.Element {
  const [open, setOpen] = useState(false);
  const [seen, setSeen] = useState(() => readSeen(storageKey));
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false);
    };
    const onPointer = (event: PointerEvent) => {
      if (root.current && !root.current.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener('keydown', onKey);
    document.addEventListener('pointerdown', onPointer);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('pointerdown', onPointer);
    };
  }, [open]);

  const toggle = () => {
    if (!open) {
      writeSeen(storageKey);
      setSeen(true);
    }
    setOpen(!open);
  };

  return (
    <div ref={root} className={styles.root}>
      {open && (
        <div className={styles.card} role="region" aria-label={label}>
          <p className={styles.text}>{children}</p>
          {href && (
            <a className={styles.link} href={href}>
              {linkLabel ?? label}
            </a>
          )}
        </div>
      )}
      <button
        type="button"
        className={[styles.pill, seen ? styles.compact : ''].join(' ')}
        aria-expanded={open}
        aria-label={label}
        title={label}
        onClick={toggle}
      >
        <Icon name="info" />
        <span className={styles.label}>{label}</span>
      </button>
    </div>
  );
}
