import { AdminOnly, AsyncView, Button, EmptyState, PageHeader, PageRange, SelectField } from '@/shared/ui';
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
        <Button variant="primary" icon="plus" onClick={() => setCreating(true)}>
          Создать пользователя
        </Button>
      </div>
      {creating && <CreateUserForm onClose={() => setCreating(false)} />}
      <div className="admin-form-grid form-md" role="group" aria-label="Фильтры">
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
                          <td>{user.captain_sports.map(sportTitle).join(', ') || '—'}</td>
                          <td>{user.city || '—'}</td>
                          <td className="nowrap">{dateRu(user.created_at)}</td>
                          <td className="right">
                            <div className="row-actions">
                              <Button
                                size="sm"
                                variant="ghost"
                                iconOnly
                                icon="edit"
                                aria-label={`Изменить ${user.username}`}
                                onClick={() => setEditingId(user.id)}
                              />
                              {confirmId === user.id ? (
                                <>
                                  <Button
                                    size="sm"
                                    variant="danger"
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
                                  </Button>
                                  <Button size="sm" variant="ghost" onClick={() => setConfirmId(null)}>
                                    Отмена
                                  </Button>
                                  {user.status !== 'blocked' && (
                                    <div className="small muted">Все сессии пользователя будут завершены</div>
                                  )}
                                </>
                              ) : (
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  iconOnly
                                  icon={user.status === 'blocked' ? 'check-circle' : 'block'}
                                  aria-label={`${user.status === 'blocked' ? 'Разблокировать' : 'Заблокировать'} ${user.username}`}
                                  onClick={() => setConfirmId(user.id)}
                                />
                              )}
                            </div>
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
      <PageHeader
        title="Пользователи и роли"
        description="Учётные записи, роли, статусы и виды спорта капитанов."
      />
      <div className="stack">
        <UsersPanel />
      </div>
    </AdminOnly>
  );
}
