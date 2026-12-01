import { type NavItem, type Section } from '@/shared/config';
import { Icon } from '@/shared/ui';
import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Link, useLocation } from 'react-router-dom';
import { AuthControls } from './AuthControls';
import { NavBadge } from './NavBadge';

interface MobileMenuProps {
  items: NavItem[];
  section: Section;
  badgeFor: (section: Section) => number;
}

const FOCUSABLE = 'a[href], button:not([disabled])';

export function MobileMenu({ items, section, badgeFor }: MobileMenuProps): React.JSX.Element {
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const sheet = useRef<HTMLDivElement>(null);
  const location = useLocation();

  useEffect(() => setOpen(false), [location.key]);

  useEffect(() => {
    if (!open) return;
    const button = trigger.current;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    sheet.current?.querySelector<HTMLElement>(FOCUSABLE)?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setOpen(false);
        return;
      }
      if (event.key !== 'Tab') return;
      const nodes = Array.from(sheet.current?.querySelectorAll<HTMLElement>(FOCUSABLE) ?? []);
      const first = nodes[0];
      const last = nodes[nodes.length - 1];
      if (!first || !last) return;
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      document.body.style.overflow = previousOverflow;
      button?.focus();
    };
  }, [open]);

  return (
    <>
      <button
        ref={trigger}
        type="button"
        className="btn btn--ghost mobile-menu"
        aria-haspopup="dialog"
        aria-expanded={open}
        data-open={open || undefined}
        onClick={() => setOpen((value) => !value)}
      >
        <Icon name="menu" /> Меню
      </button>
      {open &&
        createPortal(
          <div className="sheet" role="presentation">
            <button
              type="button"
              tabIndex={-1}
              aria-label="Закрыть меню"
              className="sheet__scrim"
              onClick={() => setOpen(false)}
            />
            <div className="sheet__panel" ref={sheet} role="dialog" aria-modal="true" aria-label="Меню">
              <div className="sheet__head">
                <span className="sheet__title">Меню</span>
                <button
                  type="button"
                  className="sheet__close"
                  aria-label="Закрыть меню"
                  onClick={() => setOpen(false)}
                >
                  <Icon name="close" />
                </button>
              </div>
              <nav className="sheet__nav" aria-label="Дополнительные разделы">
                {items.map((item) => (
                  <Link
                    key={item.section}
                    to={item.to}
                    aria-current={item.section === section ? 'page' : undefined}
                  >
                    <Icon name={item.icon} />
                    <span className="sheet__label">{item.label}</span>
                    <NavBadge count={badgeFor(item.section)} />
                  </Link>
                ))}
              </nav>
              <div className="sheet__account">
                <AuthControls />
              </div>
            </div>
          </div>,
          document.body,
        )}
    </>
  );
}
