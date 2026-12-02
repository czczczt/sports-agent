import { AdminOnly, AsyncView, EmptyState, PageHeader } from '@/shared/ui';
import { SettingRow } from './SettingRow';
import { useAdminSettings } from './useAdminSettings';

function SettingsPanel(): React.JSX.Element {
  const query = useAdminSettings();
  return (
    <AsyncView query={query} loadingText="Загрузка настроек…">
      {(items) =>
        items.length === 0 ? (
          <EmptyState title="Настроек нет" />
        ) : (
          <div className="stack">
            {items.map((item) => (
              <SettingRow key={item.key} item={item} />
            ))}
          </div>
        )
      }
    </AsyncView>
  );
}

export function AdminSettingsView(): React.JSX.Element {
  return (
    <AdminOnly>
      <PageHeader
        title="Системные настройки"
        description="Параметры проверки, сопоставления и расчёта рейтинга."
      />
      <SettingsPanel />
    </AdminOnly>
  );
}
