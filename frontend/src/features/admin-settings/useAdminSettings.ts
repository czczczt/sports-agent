import type { AdminSettingKey } from '@/shared/api';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { adminSettingsApi } from './api';

const key = ['admin', 'settings'] as const;

export function useAdminSettings() {
  return useQuery({ queryKey: key, queryFn: ({ signal }) => adminSettingsApi.list(signal) });
}

export function useUpdateSetting() {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: ({ key: name, value }: { key: AdminSettingKey; value: string | number }) =>
      adminSettingsApi.update(name, value),
    onSuccess: () => cache.invalidateQueries({ queryKey: key }),
  });
}
