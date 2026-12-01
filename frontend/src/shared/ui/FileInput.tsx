import { forwardRef, useId, useRef, useState } from 'react';
import type { ChangeEvent, DragEvent } from 'react';
import { Icon } from './Icon';
import styles from './FileInput.module.css';

interface FileInputProps {
  label: string;
  accept?: string;
  disabled?: boolean;
  describedBy?: string;
  onChange?: (file: File | null) => void;
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} Б`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} КБ`;
  return `${(bytes / 1024 / 1024).toFixed(1)} МБ`;
}

export const FileInput = forwardRef<HTMLInputElement, FileInputProps>(function FileInput(
  { label, accept, disabled, describedBy, onChange },
  ref,
) {
  const labelId = useId();
  const inner = useRef<HTMLInputElement | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);

  const setRef = (el: HTMLInputElement | null) => {
    inner.current = el;
    if (typeof ref === 'function') ref(el);
    else if (ref) ref.current = el;
  };

  const pick = (next: File | null) => {
    setFile(next);
    onChange?.(next);
  };

  const handleChange = (e: ChangeEvent<HTMLInputElement>) => pick(e.target.files?.[0] ?? null);

  const handleDrop = (e: DragEvent<HTMLLabelElement>) => {
    e.preventDefault();
    setDragging(false);
    const dropped = e.dataTransfer.files;
    if (disabled || !dropped.length || !inner.current) return;
    inner.current.files = dropped;
    pick(dropped[0] ?? null);
  };

  const clear = () => {
    if (inner.current) inner.current.value = '';
    pick(null);
  };

  return (
    <div className={styles.root}>
      <span id={labelId} className={styles.caption}>
        {label}
      </span>
      <div className={styles.row}>
        <label
          className={styles.zone}
          data-dragging={dragging || undefined}
          data-disabled={disabled || undefined}
          onDragOver={(e) => {
            e.preventDefault();
            if (!disabled) setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
        >
          <input
            ref={setRef}
            type="file"
            className={styles.native}
            accept={accept}
            disabled={disabled}
            aria-labelledby={labelId}
            aria-describedby={describedBy}
            onChange={handleChange}
          />
          <Icon name="upload" className={styles.icon} />
          {file ? (
            <span className={styles.text}>
              <span className={styles.name}>{file.name}</span>
              <span className={styles.muted}>{formatSize(file.size)}</span>
            </span>
          ) : (
            <span className={styles.text}>
              <span className={styles.action}>Выбрать файл</span>
              <span className={styles.muted}>или перетащите сюда</span>
            </span>
          )}
        </label>
        {file && (
          <button
            type="button"
            className={styles.clear}
            aria-label="Убрать файл"
            disabled={disabled}
            onClick={clear}
          >
            <Icon name="close" className={styles.clearIcon} />
          </button>
        )}
      </div>
    </div>
  );
});
