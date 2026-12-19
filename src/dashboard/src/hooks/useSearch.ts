import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { searchApi } from '@/api/endpoints';
import type { SavedSearch } from '@/types';
import toast from 'react-hot-toast';

const SEARCH_QUERY_KEY = 'search';

export function useSearch(query: string, filters?: Record<string, unknown>) {
  return useQuery({
    queryKey: [SEARCH_QUERY_KEY, 'results', query, filters],
    queryFn: () => searchApi.search(query, filters),
    enabled: query.length > 0,
    placeholderData: (previousData) => previousData,
  });
}

export function useSearchSuggestions(query: string) {
  return useQuery({
    queryKey: [SEARCH_QUERY_KEY, 'suggestions', query],
    queryFn: () => searchApi.getSuggestions(query),
    enabled: query.length >= 2,
    staleTime: 1000 * 60 * 5,
  });
}

export function useSearchFacets(query: string) {
  return useQuery({
    queryKey: [SEARCH_QUERY_KEY, 'facets', query],
    queryFn: () => searchApi.getFacets(query),
    enabled: query.length > 0,
  });
}

export function useSavedSearches() {
  return useQuery({
    queryKey: [SEARCH_QUERY_KEY, 'saved'],
    queryFn: () => searchApi.listSavedSearches(),
  });
}

export function useSavedSearch(id: string | undefined) {
  return useQuery({
    queryKey: [SEARCH_QUERY_KEY, 'saved', id],
    queryFn: () => searchApi.getSavedSearch(id!),
    enabled: !!id,
  });
}

export function useSaveSearch() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: { name: string; query: string; filters: Record<string, unknown> }) => searchApi.saveSearch(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [SEARCH_QUERY_KEY, 'saved'] });
      toast.success('Search saved');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to save search');
    },
  });
}

export function useUpdateSavedSearch() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: Partial<SavedSearch> }) => searchApi.updateSavedSearch(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [SEARCH_QUERY_KEY, 'saved'] });
      toast.success('Saved search updated');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to update saved search');
    },
  });
}

export function useDeleteSavedSearch() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => searchApi.deleteSavedSearch(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [SEARCH_QUERY_KEY, 'saved'] });
      toast.success('Saved search deleted');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to delete saved search');
    },
  });
}