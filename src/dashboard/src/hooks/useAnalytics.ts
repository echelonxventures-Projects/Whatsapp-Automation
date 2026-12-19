import { useQuery } from '@tanstack/react-query';
import { analyticsApi } from '@/api/endpoints';
import type { AnalyticsData } from '@/types';

const ANALYTICS_QUERY_KEY = 'analytics';

export function useAnalyticsOverview(params?: { dateFrom?: string; dateTo?: string; interval?: string }) {
  return useQuery({
    queryKey: [ANALYTICS_QUERY_KEY, 'overview', params],
    queryFn: () => analyticsApi.getOverview(params),
    staleTime: 1000 * 60 * 5, // 5 minutes
  });
}

export function useMessageVolume(params?: { dateFrom?: string; dateTo?: string; interval?: string }) {
  return useQuery({
    queryKey: [ANALYTICS_QUERY_KEY, 'message-volume', params],
    queryFn: () => analyticsApi.getMessageVolume(params),
    staleTime: 1000 * 60 * 5,
  });
}

export function useContactGrowth(params?: { dateFrom?: string; dateTo?: string; interval?: string }) {
  return useQuery({
    queryKey: [ANALYTICS_QUERY_KEY, 'contact-growth', params],
    queryFn: () => analyticsApi.getContactGrowth(params),
    staleTime: 1000 * 60 * 5,
  });
}

export function useChatActivity(params?: { dateFrom?: string; dateTo?: string; interval?: string }) {
  return useQuery({
    queryKey: [ANALYTICS_QUERY_KEY, 'chat-activity', params],
    queryFn: () => analyticsApi.getChatActivity(params),
    staleTime: 1000 * 60 * 5,
  });
}

export function useMediaTypes(params?: { dateFrom?: string; dateTo?: string }) {
  return useQuery({
    queryKey: [ANALYTICS_QUERY_KEY, 'media-types', params],
    queryFn: () => analyticsApi.getMediaTypes(params),
    staleTime: 1000 * 60 * 5,
  });
}

export function useIngestionPerformance(params?: { dateFrom?: string; dateTo?: string; interval?: string }) {
  return useQuery({
    queryKey: [ANALYTICS_QUERY_KEY, 'ingestion-performance', params],
    queryFn: () => analyticsApi.getIngestionPerformance(params),
    staleTime: 1000 * 60 * 5,
  });
}

export function useTopContacts(params?: { limit?: number; dateFrom?: string; dateTo?: string }) {
  return useQuery({
    queryKey: [ANALYTICS_QUERY_KEY, 'top-contacts', params],
    queryFn: () => analyticsApi.getTopContacts(params),
    staleTime: 1000 * 60 * 5,
  });
}

export function useTopChats(params?: { limit?: number; dateFrom?: string; dateTo?: string }) {
  return useQuery({
    queryKey: [ANALYTICS_QUERY_KEY, 'top-chats', params],
    queryFn: () => analyticsApi.getTopChats(params),
    staleTime: 1000 * 60 * 5,
  });
}

export function useResponseTimes(params?: { dateFrom?: string; dateTo?: string; interval?: string }) {
  return useQuery({
    queryKey: [ANALYTICS_QUERY_KEY, 'response-times', params],
    queryFn: () => analyticsApi.getResponseTimes(params),
    staleTime: 1000 * 60 * 5,
  });
}

export function useMessageTypes(params?: { dateFrom?: string; dateTo?: string }) {
  return useQuery({
    queryKey: [ANALYTICS_QUERY_KEY, 'message-types', params],
    queryFn: () => analyticsApi.getMessageTypes(params),
    staleTime: 1000 * 60 * 5,
  });
}

export function useDirections(params?: { dateFrom?: string; dateTo?: string }) {
  return useQuery({
    queryKey: [ANALYTICS_QUERY_KEY, 'directions', params],
    queryFn: () => analyticsApi.getDirections(params),
    staleTime: 1000 * 60 * 5,
  });
}

export function useStatuses(params?: { dateFrom?: string; dateTo?: string }) {
  return useQuery({
    queryKey: [ANALYTICS_QUERY_KEY, 'statuses', params],
    queryFn: () => analyticsApi.getStatuses(params),
    staleTime: 1000 * 60 * 5,
  });
}

export function useExportAnalytics(type: string, params?: Record<string, unknown>) {
  return useQuery({
    queryKey: [ANALYTICS_QUERY_KEY, 'export', type, params],
    queryFn: () => analyticsApi.exportReport(type, params),
    enabled: false, // Manual trigger
  });
}