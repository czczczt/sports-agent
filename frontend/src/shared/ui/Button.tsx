import type { AnchorHTMLAttributes, ButtonHTMLAttributes, ReactNode } from 'react';
import { Link, type LinkProps } from 'react-router-dom';
import { Icon, type IconName } from './Icon';
import styles from './Button.module.css';

type Common = {
  size?: 'sm' | 'md';
  variant?: 'primary' | 'secondary' | 'danger' | 'ghost';
  icon?: IconName;
  loading?: boolean;
  block?: boolean;
  children?: ReactNode;
};

type IconOnly = { iconOnly: true; icon: IconName; 'aria-label': string };
type WithText = { iconOnly?: false };

type NativeProps = Common &
  Omit<ButtonHTMLAttributes<HTMLButtonElement>, keyof Common> & { to?: undefined; href?: undefined };
type RouterProps = Common & Omit<LinkProps, keyof Common> & { to: LinkProps['to']; href?: undefined };
type AnchorProps = Common &
  Omit<AnchorHTMLAttributes<HTMLAnchorElement>, keyof Common> & { href: string; to?: undefined };

export type ButtonProps = (NativeProps | RouterProps | AnchorProps) & (IconOnly | WithText);

export function Button(props: ButtonProps): React.JSX.Element {
  const {
    size = 'md',
    variant = 'secondary',
    icon,
    iconOnly,
    loading,
    block,
    children,
    className,
    ...rest
  } = props;
  const cls = [
    styles.button,
    styles[size],
    styles[variant],
    iconOnly ? styles.iconOnly : '',
    block ? styles.block : '',
    loading ? styles.loading : '',
    className ?? '',
  ]
    .filter(Boolean)
    .join(' ');
  const content = (
    <>
      {loading ? <span className={styles.spinner} aria-hidden="true" /> : icon && <Icon name={icon} />}
      {!iconOnly && children}
    </>
  );
  const label = (rest as { 'aria-label'?: string })['aria-label'];

  if ('to' in rest && rest.to !== undefined) {
    return (
      <Link
        {...(rest as LinkProps)}
        className={cls}
        title={(rest as LinkProps).title ?? (iconOnly ? label : undefined)}
      >
        {content}
      </Link>
    );
  }
  if ('href' in rest && rest.href !== undefined) {
    const a = rest as AnchorHTMLAttributes<HTMLAnchorElement>;
    return (
      <a {...a} className={cls} title={a.title ?? (iconOnly ? label : undefined)}>
        {content}
      </a>
    );
  }
  const b = rest as ButtonHTMLAttributes<HTMLButtonElement>;
  return (
    <button
      type="button"
      {...b}
      className={cls}
      disabled={b.disabled || loading}
      aria-busy={loading || undefined}
      title={b.title ?? (iconOnly ? label : undefined)}
    >
      {content}
    </button>
  );
}
