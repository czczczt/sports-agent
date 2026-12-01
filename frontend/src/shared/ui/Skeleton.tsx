import type { CSSProperties } from 'react';
import styles from './Skeleton.module.css';

interface SkeletonProps {
  width?: CSSProperties['width'];
  height?: CSSProperties['height'];
  className?: string;
}

export function Skeleton({ width = '100%', height = 16, className }: SkeletonProps) {
  return (
    <span
      className={className ? `${styles.root} ${className}` : styles.root}
      style={{ width, height }}
      aria-hidden="true"
    />
  );
}
