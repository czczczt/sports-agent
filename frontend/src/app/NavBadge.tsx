export function NavBadge({ count }: { count: number }): React.JSX.Element | null {
  if (count <= 0) return null;
  return (
    <span className="nav-badge" role="img" aria-label={`Заявок на рассмотрении: ${count}`}>
      {count > 99 ? '99+' : count}
    </span>
  );
}
