import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ingestionApi } from '@/api/endpoints';
import type { IngestionConnector, IngestionFilters, IngestionJob, JobFilters, ConnectorForm } from '@/types';
import toast from 'react-hot-toast';

const INGESTION_QUERY_KEY = 'ingestion';

export function useConnectors(filters?: IngestionFilters) {
  return useQuery({
    queryKey: [INGESTION_QUERY_KEY, 'connectors', filters],
    queryFn: () => ingestionApi.listConnectors(filters),
    placeholderData: (previousData) => previousData,
  });
}

export function useConnector(id: string | undefined) {
  return useQuery({
    queryKey: [INGESTION_QUERY_KEY, 'connector', id],
    queryFn: () => ingestionApi.getConnector(id!),
    enabled: !!id,
  });
}

export function useCreateConnector() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: ConnectorForm) => ingestionApi.createConnector(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [INGESTION_QUERY_KEY, 'connectors'] });
      toast.success('Connector created');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to create connector');
    },
  });
}

export function useUpdateConnector() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: Partial<ConnectorForm> }) => ingestionApi.updateConnector(id, data),
    onSuccess: (_, { id }) => {
      queryClient.invalidateQueries({ queryKey: [INGESTION_QUERY_KEY, 'connectors'] });
      queryClient.invalidateQueries({ queryKey: [INGESTION_QUERY_KEY, 'connector', id] });
      toast.success('Connector updated');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to update connector');
    },
  });
}

export function useDeleteConnector() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => ingestionApi.deleteConnector(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [INGESTION_QUERY_KEY, 'connectors'] });
      toast.success('Connector deleted');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to delete connector');
    },
  });
}

export function useTestConnector() {
  return useMutation({
    mutationFn: (id: string) => ingestionApi.testConnector(id),
    onSuccess: (data) => {
      if (data.data.success) {
        toast.success('Connector test successful');
      } else {
        toast.error('Connector test failed');
      }
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to test connector');
    },
  });
}

export function useEnableConnector() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => ingestionApi.enableConnector(id),
    onSuccess: (_, id) => {
      queryClient.invalidateQueries({ queryKey: [INGESTION_QUERY_KEY, 'connectors'] });
      queryClient.invalidateQueries({ queryKey: [INGESTION_QUERY_KEY, 'connector', id] });
      toast.success('Connector enabled');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to enable connector');
    },
  });
}

export function useDisableConnector() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => ingestionApi.disableConnector(id),
    onSuccess: (_, id) => {
      queryClient.invalidateQueries({ queryKey: [INGESTION_QUERY_KEY, 'connectors'] });
      queryClient.invalidateQueries({ queryKey: [INGESTION_QUERY_KEY, 'connector', id] });
      toast.success('Connector disabled');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to disable connector');
    },
  });
}

// Jobs
export function useJobs(filters?: JobFilters) {
  return useQuery({
    queryKey: [INGESTION_QUERY_KEY, 'jobs', filters],
    queryFn: () => ingestionApi.listJobs(filters),
    placeholderData: (previousData) => previousData,
  });
}

export function useJob(id: string | undefined) {
  return useQuery({
    queryKey: [INGESTION_QUERY_KEY, 'job', id],
    queryFn: () => ingestionApi.getJob(id!),
    enabled: !!id,
    refetchInterval: (query) => {
      const job = query.state.data?.data;
      return job && (job.status === 'running' || job.status === 'pending') ? 3000 : false;
    },
  });
}

export function useTriggerJob() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ connectorId, type }: { connectorId: string; type?: IngestionJob['type'] }) =>
      ingestionApi.triggerJob(connectorId, type),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [INGESTION_QUERY_KEY, 'jobs'] });
      toast.success('Ingestion job triggered');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to trigger job');
    },
  });
}

export function useCancelJob() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => ingestionApi.cancelJob(id),
    onSuccess: (_, id) => {
      queryClient.invalidateQueries({ queryKey: [INGESTION_QUERY_KEY, 'jobs'] });
      queryClient.invalidateQueries({ queryKey: [INGESTION_QUERY_KEY, 'job', id] });
      toast.success('Job cancelled');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to cancel job');
    },
  });
}

export function useRetryJob() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => ingestionApi.retryJob(id),
    onSuccess: (_, id) => {
      queryClient.invalidateQueries({ queryKey: [INGESTION_QUERY_KEY, 'jobs'] });
      queryClient.invalidateQueries({ queryKey: [INGESTION_QUERY_KEY, 'job', id] });
      toast.success('Job retry triggered');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to retry job');
    },
  });
}

export function useJobLogs(id: string | undefined) {
  return useQuery({
    queryKey: [INGESTION_QUERY_KEY, 'job-logs', id],
    queryFn: () => ingestionApi.getJobLogs(id!),
    enabled: !!id,
  });
}

// Stats
export function useIngestionStats(connectorId?: string) {
  return useQuery({
    queryKey: [INGESTION_QUERY_KEY, 'stats', connectorId],
    queryFn: () => ingestionApi.getStats(connectorId),
    refetchInterval: 30000,
  });
}