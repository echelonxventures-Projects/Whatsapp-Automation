import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { mediaApi } from '@/api/endpoints';
import type { MediaItem, MediaFilters } from '@/types';
import toast from 'react-hot-toast';

const MEDIA_QUERY_KEY = 'media';

export function useMedia(filters?: MediaFilters) {
  return useQuery({
    queryKey: [MEDIA_QUERY_KEY, 'list', filters],
    queryFn: () => mediaApi.list(filters),
    placeholderData: (previousData) => previousData,
  });
}

export function useMediaItem(id: string | undefined) {
  return useQuery({
    queryKey: [MEDIA_QUERY_KEY, 'detail', id],
    queryFn: () => mediaApi.get(id!),
    enabled: !!id,
  });
}

export function useUploadMedia() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ file, chatId, contactId }: { file: File; chatId?: string; contactId?: string }) =>
      mediaApi.upload(file, chatId, contactId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [MEDIA_QUERY_KEY, 'list'] });
      toast.success('Media uploaded');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to upload media');
    },
  });
}

export function useDownloadMedia() {
  return useMutation({
    mutationFn: ({ id, filename }: { id: string; filename?: string }) => mediaApi.download(id, filename),
    onError: (error: any) => {
      toast.error(error.message || 'Failed to download media');
    },
  });
}

export function useGetPresignedUrl() {
  return useMutation({
    mutationFn: ({ id, expiry }: { id: string; expiry?: number }) => mediaApi.getPresignedUrl(id, expiry),
    onError: (error: any) => {
      toast.error(error.message || 'Failed to get presigned URL');
    },
  });
}

export function useDeleteMedia() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => mediaApi.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [MEDIA_QUERY_KEY, 'list'] });
      toast.success('Media deleted');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to delete media');
    },
  });
}

export function useBulkDeleteMedia() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (ids: string[]) => mediaApi.bulkDelete(ids),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [MEDIA_QUERY_KEY, 'list'] });
      toast.success('Media deleted');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to delete media');
    },
  });
}

export function useMediaMetadata(id: string | undefined) {
  return useQuery({
    queryKey: [MEDIA_QUERY_KEY, 'metadata', id],
    queryFn: () => mediaApi.getMetadata(id!),
    enabled: !!id,
  });
}

export function useUpdateMediaMetadata() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ id, metadata }: { id: string; metadata: Record<string, unknown> }) =>
      mediaApi.updateMetadata(id, metadata),
    onSuccess: (_, { id }) => {
      queryClient.invalidateQueries({ queryKey: [MEDIA_QUERY_KEY, 'detail', id] });
      queryClient.invalidateQueries({ queryKey: [MEDIA_QUERY_KEY, 'metadata', id] });
      toast.success('Metadata updated');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to update metadata');
    },
  });
}