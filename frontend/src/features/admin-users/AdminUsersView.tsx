import { AdminOnly, AsyncView, EmptyState, PageRange, SelectField } from '@/shared/ui';
import { dateRu, sportTitle } from '@/shared/lib';
import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { labelOf, roleOptions, statusOptions } from './options';
import { CreateUserForm } from './CreateUserForm';
import { UserForm } from './UserForm';
import { USERS_PAGE_SIZE } from './api';
import { useAdminUsers, useUpdateUser } from './useAdminUsers';

const anyRole = [{ value: '', label: 'Все роли' }, ...roleOptions];
const anyStatus = [{ value: '', label: 'Все статусы' }, ...statusOptions];

function UsersPanel(): React.JSX.Element {
  const [params, setParams] = useSearchParams();
  const [editingId, setEditingId] = useState<number | null>(null);
  const [creating, setCreating] = useState(false);
  const [confirmId, setConfirmId] = useState<number | null>(null);
  const toggle = useUpdateUser();
  const filters = {
    role: params.get('role') ?? '',
    status: params.get('status') ?? '',
    offset: Number(params.get('offset')) || 0,
  };
  const query = useAdminUsers(filters);
  const setFilter = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== 'offset') next.delete('offset');
    setParams(next);
  };

  return (
    <>
      <div className="admin-actions">
        <button type="button" className="btn btn--sm btn--primary" onClick={() => setCreating(true)}>
          Создать пользователя
        </button>
      </div>
      {creating && <CreateUserForm onClose={() => setCreating(false)} />}
      <div className="admin-form-grid" role="group" aria-label="Фильтры">
        <SelectField
          label="Роль"
          name="filter-role"
          value={filters.role}
          onChange={(v) => setFilter('role', v)}
          options={anyRole}
        />
        <SelectField
          label="Статус"
          name="filter-status"
          value={filters.status}
          onChange={(v) => setFilter('status', v)}
          options={anyStatus}
        />
      </div>
      <AsyncView query={query} loadingText="Загрузка пользователей…">
        {({ items: users, total }) => {
          const editing = users.find((user) => user.id === editingId);
          return (
            <>
              {editing && <UserForm key={editing.id} user={editing} onClose={() => setEditingId(null)} />}
              {toggle.error && (
                <div className="admin-notice" data-error role="alert">
                  {toggle.error.message}
                </div>
              )}
              {users.length === 0 ? (
                <EmptyState title="Пользователей не найдено" text="Измените фильтры." />
              ) : (
                <div className="card table-wrap">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Логин</th>
                        <th>Имя</th>
                        <th>Роль</th>
                        <th>Статус</th>
                        <th>Виды спорта</th>
                        <th>Город</th>
                        <th>Создан</th>
                        <th />
                      </tr>
                    </thead>
                    <tbody>
                      {users.map((user) => (
                        <tr key={user.id}>
                          <td>{user.username}</td>
                          <td>{user.display_name || '—'}</td>
                          <td>{labelOf(roleOptions, user.role)}</td>
                          <td>{labelOf(statusOptions, user.status)}</td>
                          <td>{(user.captain_sports ?? []).map(sportTitle).join(', ') || '—'}</td>
                          <td>{user.city || '—'}</td>
                          <td className="nowrap">{dateRu(user.created_at)}</td>
                          <td className="right">
                            <button
                              type="button"
                              className="btn btn--sm btn--ghost"
                              aria-label={`Изменить ${user.username}`}
                              onClick={() => setEditingId(user.id)}
                            >
                              Изменить
                            </button>
                            {confirmId === user.id ? (
                              <>
                                <button
                                  type="button"
                                  className="btn btn--sm btn--danger"
                                  disabled={toggle.isPending}
                                  onClick={() =>
                                    toggle.mutate(
                                      {
                                        id: user.id,
                                        body: { status: user.status === 'blocked' ? 'active' : 'blocked' },
                                      },
                                      { onSettled: () => setConfirmId(null) },
                                    )
                                  }
                                >
                                  Подтвердить {user.username}
                                </button>
                                <button
                                  type="button"
                                  className="btn btn--sm btn--ghost"
                                  onClick={() => setConfirmId(null)}
                                >
                                  Отмена
                                </button>
                                {user.status !== 'blocked' && (
                                  <div className="small muted">Все сессии пользователя будут завершены</div>
                                )}
                              </>
                            ) : (
                              <button
                                type="button"
                                className="btn btn--sm btn--ghost"
                                aria-label={`${user.status === 'blocked' ? 'Разблокировать' : 'Заблокировать'} ${user.username}`}
                                onClick={() => setConfirmId(user.id)}
                              >
                                {user.status === 'blocked' ? 'Разблокировать' : 'Заблокировать'}
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              {users.length > 0 && (
                <PageRange
                  offset={filters.offset}
                  count={users.length}
                  total={total}
                  pageSize={USERS_PAGE_SIZE}
                  onOffset={(offset) => setFilter('offset', String(offset))}
                />
              )}
            </>
          );
        }}
      </AsyncView>
    </>
  );
}

export function AdminUsersView(): React.JSX.Element {
  return (
    <AdminOnly>
      <div className="page-head">
        <div className="page-head__text">
          <h1 className="h1 h1-sm">Пользователи и роли</h1>
          <p className="lead">Учётные записи, роли, статусы и виды спорта капитанов.</p>
        </div>
      </div>
      <div className="stack">
        <UsersPanel />
      </div>
    </AdminOnly>
  );
}
