interface PageRangeProps {
  offset: number;
  count: number;
  total: number;
  pageSize: number;
  onOffset: (offset: number) => void;
}

export function PageRange({ offset, count, total, pageSize, onOffset }: PageRangeProps): React.JSX.Element {
  return (
    <div className="admin-actions">
      <span className="small muted">
        {offset + 1}–{offset + count} из {total}
      </span>
      <button
        type="button"
        className="btn btn--sm btn--ghost"
        disabled={offset === 0}
        onClick={() => onOffset(Math.max(0, offset - pageSize))}
      >
        Назад
      </button>
      <button
        type="button"
        className="btn btn--sm btn--ghost"
        disabled={offset + count >= total}
        onClick={() => onOffset(offset + pageSize)}
      >
        Вперёд
      </button>
    </div>
  );
}
