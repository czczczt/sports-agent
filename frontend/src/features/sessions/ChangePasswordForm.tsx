import { ApiError, authErrorMessage } from '@/shared/api';
import { zodResolver } from '@hookform/resolvers/zod';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { Button, FormField } from '@/shared/ui';
import { sessionsApi } from './api';
import styles from './ChangePasswordForm.module.css';

const MIN_PASSWORD = 10;
const MAX_PASSWORD = 128;

const schema = z
  .object({
    current_password: z.string().min(1, 'Введите текущий пароль'),
    new_password: z
      .string()
      .min(MIN_PASSWORD, `Пароль должен содержать не менее ${MIN_PASSWORD} символов`)
      .max(MAX_PASSWORD, `Пароль должен содержать не более ${MAX_PASSWORD} символов`),
    confirm_password: z.string(),
  })
  .refine((v) => v.new_password === v.confirm_password, {
    path: ['confirm_password'],
    message: 'Пароли не совпадают',
  });

type Values = z.infer<typeof schema>;

const FIELDS = [
  { name: 'current_password', label: 'Текущий пароль', autoComplete: 'current-password' },
  { name: 'new_password', label: 'Новый пароль', autoComplete: 'new-password' },
  { name: 'confirm_password', label: 'Повторите новый пароль', autoComplete: 'new-password' },
] as const;

function failureMessage(err: unknown): string {
  if (err instanceof ApiError && err.status === 422) return 'Проверьте введённые данные';
  return authErrorMessage(err, 'Не удалось сменить пароль');
}

export function ChangePasswordForm(): React.JSX.Element {
  const { register, handleSubmit, reset } = useForm<Values>({ resolver: zodResolver(schema) });
  const change = useMutation({ mutationFn: sessionsApi.changePassword });
  const [error, setError] = useState('');
  const [success, setSuccess] = useState(false);

  const submit = handleSubmit(
    async ({ current_password, new_password }) => {
      setError('');
      setSuccess(false);
      try {
        await change.mutateAsync({ current_password, new_password });
        reset();
        setSuccess(true);
      } catch (err) {
        setError(failureMessage(err));
      }
    },
    (errors) => {
      setSuccess(false);
      setError(Object.values(errors)[0]?.message ?? 'Проверьте поля формы');
    },
  );

  return (
    <form onSubmit={submit} className={`card card--pad ${styles.form}`} aria-label="Смена пароля">
      <h2 className="h2">Сменить пароль</h2>
      {FIELDS.map((field) => (
        <FormField
          key={field.name}
          label={field.label}
          hint={field.name === 'new_password' ? `Не менее ${MIN_PASSWORD} символов` : undefined}
        >
          {(a11y) => (
            <input
              {...a11y}
              {...register(field.name)}
              className={`input ${styles.input}`}
              type="password"
              autoComplete={field.autoComplete}
              disabled={change.isPending}
            />
          )}
        </FormField>
      ))}
      {error && (
        <div className="auth-error" role="alert">
          {error}
        </div>
      )}
      {success && (
        <div className="admin-notice" role="status">
          Пароль изменён. Остальные сессии завершены.
        </div>
      )}
      <div>
        <Button type="submit" variant="primary" loading={change.isPending}>
          {change.isPending ? 'Сохранение…' : 'Сменить пароль'}
        </Button>
      </div>
    </form>
  );
}
