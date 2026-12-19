import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { chatApi } from '@/api/endpoints';
import { useDataStore } from '@/store/dataStore';
import type { Chat, ChatFilters, ChatForm } from '@/types';
import toast from 'react-hot-toast';

const CHATS_QUERY_KEY = 'chats';

export function useChats(filters?: ChatFilters) {
  return useQuery({
    queryKey: [CHATS_QUERY_KEY, 'list', filters],
    queryFn: () => chatApi.list(filters),
    placeholderData: (previousData) => previousData,
  });
}

export function useChat(id: string | undefined) {
  return useQuery({
    queryKey: [CHATS_QUERY_KEY, 'detail', id],
    queryFn: () => chatApi.get(id!),
    enabled: !!id,
  });
}

export function useChatParticipants(chatId: string | undefined) {
  return useQuery({
    queryKey: [CHATS_QUERY_KEY, 'participants', chatId],
    queryFn: () => chatApi.getParticipants(chatId!),
    enabled: !!chatId,
  });
}

export function useCreateChat() {
  const queryClient = useQueryClient();
  const addRecentChat = useDataStore((state) => state.addRecentChat);

  return useMutation({
    mutationFn: (data: ChatForm) => chatApi.create(data),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'list'] });
      addRecentChat(data.data);
      toast.success('Chat created');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to create chat');
    },
  });
}

export function useUpdateChat() {
  const queryClient = useQueryClient();
  const addRecentChat = useDataStore((state) => state.addRecentChat);

  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: Partial<ChatForm> }) => chatApi.update(id, data),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'list'] });
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'detail', data.data.id] });
      addRecentChat(data.data);
      toast.success('Chat updated');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to update chat');
    },
  });
}

export function useDeleteChat() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => chatApi.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'list'] });
      toast.success('Chat deleted');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to delete chat');
    },
  });
}

export function useArchiveChat() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => chatApi.archive(id),
    onSuccess: (_, id) => {
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'list'] });
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'detail', id] });
      toast.success('Chat archived');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to archive chat');
    },
  });
}

export function useUnarchiveChat() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => chatApi.unarchive(id),
    onSuccess: (_, id) => {
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'list'] });
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'detail', id] });
      toast.success('Chat unarchived');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to unarchive chat');
    },
  });
}

export function usePinChat() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => chatApi.pin(id),
    onSuccess: (_, id) => {
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'list'] });
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'detail', id] });
      toast.success('Chat pinned');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to pin chat');
    },
  });
}

export function useUnpinChat() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => chatApi.unpin(id),
    onSuccess: (_, id) => {
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'list'] });
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'detail', id] });
      toast.success('Chat unpinned');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to unpin chat');
    },
  });
}

export function useMuteChat() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ id, duration }: { id: string; duration?: number }) => chatApi.mute(id, duration),
    onSuccess: (_, { id }) => {
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'list'] });
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'detail', id] });
      toast.success('Chat muted');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to mute chat');
    },
  });
}

export function useUnmuteChat() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => chatApi.unmute(id),
    onSuccess: (_, id) => {
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'list'] });
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'detail', id] });
      toast.success('Chat unmuted');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to unmute chat');
    },
  });
}

export function useMarkChatAsRead() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => chatApi.markAsRead(id),
    onSuccess: (_, id) => {
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'list'] });
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'detail', id] });
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to mark as read');
    },
  });
}

export function useMarkChatAsUnread() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => chatApi.markAsUnread(id),
    onSuccess: (_, id) => {
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'list'] });
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'detail', id] });
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to mark as unread');
    },
  });
}

export function useAddChatParticipant() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ id, contactId }: { id: string; contactId: string }) => chatApi.addParticipant(id, contactId),
    onSuccess: (_, { id }) => {
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'detail', id] });
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'participants', id] });
      toast.success('Participant added');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to add participant');
    },
  });
}

export function useRemoveChatParticipant() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ id, contactId }: { id: string; contactId: string }) => chatApi.removeParticipant(id, contactId),
    onSuccess: (_, { id }) => {
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'detail', id] });
      queryClient.invalidateQueries({ queryKey: [CHATS_QUERY_KEY, 'participants', id] });
      toast.success('Participant removed');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to remove participant');
    },
  });
}