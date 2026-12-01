import { AdminOnly, AsyncView, EmptyState } from '@/shared/ui';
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
      <div className="page-head">
        <div className="page-head__text">
          <h1 className="h1 h1-sm">Системные настройки</h1>
          <p className="lead">Параметры проверки, сопоставления и расчёта рейтинга.</p>
        </div>
      </div>
      <SettingsPanel />
    </AdminOnly>
  );
}
