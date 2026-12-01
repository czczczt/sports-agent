import { type NavItem, type Section } from '@/shared/config';
import { Icon } from '@/shared/ui';
import { useEffect, useId, useRef, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { NavBadge } from './NavBadge';

interface AdminMenuProps {
  items: NavItem[];
  section: Section;
  badgeFor: (section: Section) => number;
}

export function AdminMenu({ items, section, badgeFor }: AdminMenuProps): React.JSX.Element {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const location = useLocation();
  const menuId = useId();
  const active = items.some((item) => item.section === section);
  const badge = items.reduce((sum, item) => sum + badgeFor(item.section), 0);

  useEffect(() => setOpen(false), [location.key]);

  useEffect(() => {
    if (!open) return;
    const closeOutside = (event: PointerEvent) => {
      if (event.target instanceof Node && !root.current?.contains(event.target)) setOpen(false);
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      setOpen(false);
      trigger.current?.focus();
    };
    document.addEventListener('pointerdown', closeOutside);
    document.addEventListener('keydown', closeOnEscape);
    return () => {
      document.removeEventListener('pointerdown', closeOutside);
      document.removeEventListener('keydown', closeOnEscape);
    };
  }, [open]);

  const moveFocus = (event: React.KeyboardEvent<HTMLElement>) => {
    if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
    const links = Array.from(root.current?.querySelectorAll<HTMLElement>('a') ?? []);
    if (links.length === 0) return;
    event.preventDefault();
    const index = links.indexOf(document.activeElement as HTMLElement);
    const step = event.key === 'ArrowDown' ? 1 : -1;
    links[(index + step + links.length) % links.length]?.focus();
  };

  return (
    <div
      className="top-nav__group"
      role="presentation"
      ref={root}
      onKeyDown={moveFocus}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
    >
      <button
        ref={trigger}
        type="button"
        className="top-nav__trigger"
        aria-haspopup="true"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        aria-current={active ? 'true' : undefined}
        onClick={() => setOpen((value) => !value)}
      >
        Админ
        <Icon name="chevron" className="top-nav__caret" />
        <NavBadge count={badge} />
      </button>
      {open && (
        <div className="top-nav__menu" id={menuId}>
          {items.map((item) => (
            <Link
              key={item.section}
              to={item.to}
              aria-current={item.section === section ? 'page' : undefined}
            >
              {item.label}
              <NavBadge count={badgeFor(item.section)} />
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
