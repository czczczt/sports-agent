import { AdminOnly, AsyncView, EmptyState, PageHeader } from '@/shared/ui';
import { SourceCard } from './SourceCard';
import { useAdminSources } from './useAdminSources';

function SourcesPanel(): React.JSX.Element {
  const query = useAdminSources();
  return (
    <AsyncView query={query} loadingText="Загрузка источников…">
      {(sources) =>
        sources.length === 0 ? (
          <EmptyState title="Источников нет" text="В системе не настроены источники данных." />
        ) : (
          <div className="stack">
            {sources.map((source) => (
              <SourceCard key={source.id} source={source} />
            ))}
          </div>
        )
      }
    </AsyncView>
  );
}

export function AdminSourcesView(): React.JSX.Element {
  return (
    <AdminOnly>
      <PageHeader
        title="Источники данных"
        description="Площадки, с которых собираются протоколы: приоритет, включение, виды спорта."
      />
      <SourcesPanel />
    </AdminOnly>
  );
}
