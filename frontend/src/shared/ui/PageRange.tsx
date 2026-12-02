import { Button } from './Button';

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
      <Button
        size="sm"
        variant="secondary"
        disabled={offset === 0}
        onClick={() => onOffset(Math.max(0, offset - pageSize))}
      >
        Назад
      </Button>
      <Button
        size="sm"
        variant="secondary"
        disabled={offset + count >= total}
        onClick={() => onOffset(offset + pageSize)}
      >
        Вперёд
      </Button>
    </div>
  );
}
