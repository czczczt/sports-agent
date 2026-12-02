import { useRef, type KeyboardEvent } from 'react';
import styles from './Segmented.module.css';

export interface SegmentedOption<T extends string> {
  value: T;
  label: string;
}

interface SegmentedProps<T extends string> {
  options: readonly SegmentedOption<T>[];
  value: T;
  onChange: (value: T) => void;
  'aria-label': string;
  kind?: 'radio' | 'tab';
  className?: string;
}

export function Segmented<T extends string>({
  options,
  value,
  onChange,
  kind = 'radio',
  className,
  ...rest
}: SegmentedProps<T>): React.JSX.Element {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const current = Math.max(
    0,
    options.findIndex((o) => o.value === value),
  );

  const move = (event: KeyboardEvent, index: number) => {
    const last = options.length - 1;
    const target =
      event.key === 'ArrowRight' || event.key === 'ArrowDown'
        ? (index + 1) % options.length
        : event.key === 'ArrowLeft' || event.key === 'ArrowUp'
          ? (index + last) % options.length
          : event.key === 'Home'
            ? 0
            : event.key === 'End'
              ? last
              : null;
    if (target === null) return;
    event.preventDefault();
    refs.current[target]?.focus();
    const next = options[target];
    if (next) onChange(next.value);
  };

  return (
    <div
      role={kind === 'tab' ? 'tablist' : 'radiogroup'}
      aria-label={rest['aria-label']}
      className={[styles.segmented, className ?? ''].join(' ')}
    >
      {options.map((option, index) => {
        const active = index === current;
        return (
          <button
            key={option.value}
            ref={(el) => {
              refs.current[index] = el;
            }}
            type="button"
            role={kind === 'tab' ? 'tab' : 'radio'}
            aria-checked={kind === 'tab' ? undefined : active}
            aria-selected={kind === 'tab' ? active : undefined}
            tabIndex={active ? 0 : -1}
            className={[styles.item, active ? styles.active : ''].join(' ')}
            onClick={() => onChange(option.value)}
            onKeyDown={(event) => move(event, index)}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}
