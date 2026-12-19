import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { contactApi } from '@/api/endpoints';
import { useDataStore } from '@/store/dataStore';
import type { Contact, ContactFilters, ContactForm } from '@/types';
import toast from 'react-hot-toast';

const CONTACTS_QUERY_KEY = 'contacts';

export function useContacts(filters?: ContactFilters) {
  return useQuery({
    queryKey: [CONTACTS_QUERY_KEY, 'list', filters],
    queryFn: () => contactApi.list(filters),
    placeholderData: (previousData) => previousData,
  });
}

export function useContact(id: string | undefined) {
  return useQuery({
    queryKey: [CONTACTS_QUERY_KEY, 'detail', id],
    queryFn: () => contactApi.get(id!),
    enabled: !!id,
  });
}

export function useContactTags() {
  return useQuery({
    queryKey: [CONTACTS_QUERY_KEY, 'tags'],
    queryFn: () => contactApi.getTags(),
    staleTime: 1000 * 60 * 10,
  });
}

export function useCreateContact() {
  const queryClient = useQueryClient();
  const addRecentContact = useDataStore((state) => state.addRecentContact);

  return useMutation({
    mutationFn: (data: ContactForm) => contactApi.create(data),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: [CONTACTS_QUERY_KEY, 'list'] });
      addRecentContact(data.data);
      toast.success('Contact created');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to create contact');
    },
  });
}

export function useUpdateContact() {
  const queryClient = useQueryClient();
  const addRecentContact = useDataStore((state) => state.addRecentContact);

  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: Partial<ContactForm> }) => contactApi.update(id, data),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: [CONTACTS_QUERY_KEY, 'list'] });
      queryClient.invalidateQueries({ queryKey: [CONTACTS_QUERY_KEY, 'detail', data.data.id] });
      addRecentContact(data.data);
      toast.success('Contact updated');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to update contact');
    },
  });
}

export function useDeleteContact() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => contactApi.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [CONTACTS_QUERY_KEY, 'list'] });
      toast.success('Contact deleted');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to delete contact');
    },
  });
}

export function useBulkDeleteContacts() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (ids: string[]) => contactApi.bulkDelete(ids),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [CONTACTS_QUERY_KEY, 'list'] });
      toast.success('Contacts deleted');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to delete contacts');
    },
  });
}

export function useBulkUpdateContacts() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ ids, data }: { ids: string[]; data: Partial<ContactForm> }) => contactApi.bulkUpdate(ids, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [CONTACTS_QUERY_KEY, 'list'] });
      toast.success('Contacts updated');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to update contacts');
    },
  });
}

export function useExportContacts() {
  return useMutation({
    mutationFn: (filters?: ContactFilters) => contactApi.export(filters),
    onError: (error: any) => {
      toast.error(error.message || 'Failed to export contacts');
    },
  });
}

export function useImportContacts() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (file: File) => contactApi.import(file),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: [CONTACTS_QUERY_KEY, 'list'] });
      toast.success(`Imported ${data.data.imported} contacts${data.data.failed > 0 ? `, ${data.data.failed} failed` : ''}`);
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to import contacts');
    },
  });
}

export function useAddContactTag() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ id, tag }: { id: string; tag: string }) => contactApi.addTag(id, tag),
    onSuccess: (_, { id }) => {
      queryClient.invalidateQueries({ queryKey: [CONTACTS_QUERY_KEY, 'detail', id] });
      queryClient.invalidateQueries({ queryKey: [CONTACTS_QUERY_KEY, 'tags'] });
      toast.success('Tag added');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to add tag');
    },
  });
}

export function useRemoveContactTag() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ id, tag }: { id: string; tag: string }) => contactApi.removeTag(id, tag),
    onSuccess: (_, { id }) => {
      queryClient.invalidateQueries({ queryKey: [CONTACTS_QUERY_KEY, 'detail', id] });
      queryClient.invalidateQueries({ queryKey: [CONTACTS_QUERY_KEY, 'tags'] });
      toast.success('Tag removed');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to remove tag');
    },
  });
}

export function useMergeContacts() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ primaryId, secondaryIds }: { primaryId: string; secondaryIds: string[] }) =>
      contactApi.merge(primaryId, secondaryIds),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [CONTACTS_QUERY_KEY, 'list'] });
      toast.success('Contacts merged');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to merge contacts');
    },
  });
}