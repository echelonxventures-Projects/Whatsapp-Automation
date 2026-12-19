import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { adminApi } from '@/api/endpoints';
import type { Tenant, TenantForm, User } from '@/types';
import toast from 'react-hot-toast';

const ADMIN_QUERY_KEY = 'admin';

// Tenants
export function useAdminTenants(params?: { page?: number; pageSize?: number }) {
  return useQuery({
    queryKey: [ADMIN_QUERY_KEY, 'tenants', params],
    queryFn: () => adminApi.listTenants(params),
  });
}

export function useAdminTenant(id: string | undefined) {
  return useQuery({
    queryKey: [ADMIN_QUERY_KEY, 'tenant', id],
    queryFn: () => adminApi.getTenant(id!),
    enabled: !!id,
  });
}

export function useCreateTenant() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: TenantForm) => adminApi.createTenant(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [ADMIN_QUERY_KEY, 'tenants'] });
      toast.success('Tenant created');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to create tenant');
    },
  });
}

export function useUpdateTenant() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: Partial<TenantForm> }) => adminApi.updateTenant(id, data),
    onSuccess: (_, { id }) => {
      queryClient.invalidateQueries({ queryKey: [ADMIN_QUERY_KEY, 'tenants'] });
      queryClient.invalidateQueries({ queryKey: [ADMIN_QUERY_KEY, 'tenant', id] });
      toast.success('Tenant updated');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to update tenant');
    },
  });
}

export function useDeleteTenant() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => adminApi.deleteTenant(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [ADMIN_QUERY_KEY, 'tenants'] });
      toast.success('Tenant deleted');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to delete tenant');
    },
  });
}

export function useSuspendTenant() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => adminApi.suspendTenant(id),
    onSuccess: (_, id) => {
      queryClient.invalidateQueries({ queryKey: [ADMIN_QUERY_KEY, 'tenants'] });
      queryClient.invalidateQueries({ queryKey: [ADMIN_QUERY_KEY, 'tenant', id] });
      toast.success('Tenant suspended');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to suspend tenant');
    },
  });
}

export function useActivateTenant() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => adminApi.activateTenant(id),
    onSuccess: (_, id) => {
      queryClient.invalidateQueries({ queryKey: [ADMIN_QUERY_KEY, 'tenants'] });
      queryClient.invalidateQueries({ queryKey: [ADMIN_QUERY_KEY, 'tenant', id] });
      toast.success('Tenant activated');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to activate tenant');
    },
  });
}

// System Health
export function useSystemHealth() {
  return useQuery({
    queryKey: [ADMIN_QUERY_KEY, 'system-health'],
    queryFn: () => adminApi.getSystemHealth(),
    refetchInterval: 30000, // 30 seconds
  });
}

export function useSystemMetrics() {
  return useQuery({
    queryKey: [ADMIN_QUERY_KEY, 'metrics'],
    queryFn: () => adminApi.getMetrics(),
    refetchInterval: 10000, // 10 seconds
  });
}

// Audit Logs
export function useAuditLogs(params?: {
  page?: number;
  pageSize?: number;
  userId?: string;
  action?: string;
  resource?: string;
  dateFrom?: string;
  dateTo?: string;
}) {
  return useQuery({
    queryKey: [ADMIN_QUERY_KEY, 'audit-logs', params],
    queryFn: () => adminApi.listAuditLogs(params),
  });
}

export function useAuditLog(id: string | undefined) {
  return useQuery({
    queryKey: [ADMIN_QUERY_KEY, 'audit-log', id],
    queryFn: () => adminApi.getAuditLog(id!),
    enabled: !!id,
  });
}

// All Users
export function useAdminUsers(params?: { page?: number; pageSize?: number }) {
  return useQuery({
    queryKey: [ADMIN_QUERY_KEY, 'users', params],
    queryFn: () => adminApi.listAllUsers(params),
  });
}

export function useImpersonateUser() {
  return useMutation({
    mutationFn: (userId: string) => adminApi.impersonateUser(userId),
    onSuccess: (data) => {
      // Store the impersonation token
      localStorage.setItem('impersonation_token', data.data.accessToken);
      toast.success('Impersonation started');
      window.location.reload();
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to impersonate user');
    },
  });
}