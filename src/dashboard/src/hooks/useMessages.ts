import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { messageApi } from '@/api/endpoints';
import { useDataStore } from '@/store/dataStore';
import type { Message, MessageFilters, MessageForm } from '@/types';
import toast from 'react-hot-toast';

const MESSAGES_QUERY_KEY = 'messages';

export function useMessages(filters?: MessageFilters) {
  return useQuery({
    queryKey: [MESSAGES_QUERY_KEY, 'list', filters],
    queryFn: () => messageApi.list(filters),
    placeholderData: (previousData) => previousData,
  });
}

export function useMessage(id: string | undefined) {
  return useQuery({
    queryKey: [MESSAGES_QUERY_KEY, 'detail', id],
    queryFn: () => messageApi.get(id!),
    enabled: !!id,
  });
}

export function useConversation(chatId: string | undefined, before?: string, limit?: number) {
  return useQuery({
    queryKey: [MESSAGES_QUERY_KEY, 'conversation', chatId, before, limit],
    queryFn: () => messageApi.getConversation(chatId!, before, limit),
    enabled: !!chatId,
  });
}

export function useSearchMessages(query: string, filters?: MessageFilters) {
  return useQuery({
    queryKey: [MESSAGES_QUERY_KEY, 'search', query, filters],
    queryFn: () => messageApi.search(query, filters),
    enabled: query.length > 0,
  });
}

export function useCreateMessage() {
  const queryClient = useQueryClient();
  const addRecentMessage = useDataStore((state) => state.addRecentMessage);

  return useMutation({
    mutationFn: (data: MessageForm) => messageApi.create(data),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: [MESSAGES_QUERY_KEY, 'list'] });
      addRecentMessage(data.data);
      toast.success('Message sent');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to send message');
    },
  });
}

export function useSendMessage() {
  const queryClient = useQueryClient();
  const addRecentMessage = useDataStore((state) => state.addRecentMessage);

  return useMutation({
    mutationFn: ({ chatId, data }: { chatId: string; data: Omit<MessageForm, 'chatId'> }) =>
      messageApi.send(chatId, data),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: [MESSAGES_QUERY_KEY, 'list'] });
      queryClient.invalidateQueries({ queryKey: [MESSAGES_QUERY_KEY, 'conversation', data.data.chatId] });
      addRecentMessage(data.data);
      toast.success('Message sent');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to send message');
    },
  });
}

export function useUpdateMessage() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: { content: Message['content'] } }) => messageApi.update(id, data),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: [MESSAGES_QUERY_KEY, 'list'] });
      queryClient.invalidateQueries({ queryKey: [MESSAGES_QUERY_KEY, 'detail', data.data.id] });
      queryClient.invalidateQueries({ queryKey: [MESSAGES_QUERY_KEY, 'conversation'] });
      toast.success('Message updated');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to update message');
    },
  });
}

export function useDeleteMessage() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => messageApi.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [MESSAGES_QUERY_KEY, 'list'] });
      toast.success('Message deleted');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to delete message');
    },
  });
}

export function useForwardMessage() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ messageId, chatIds }: { messageId: string; chatIds: string[] }) => messageApi.forward(messageId, chatIds),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [MESSAGES_QUERY_KEY, 'list'] });
      toast.success('Message forwarded');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to forward message');
    },
  });
}

export function useReactToMessage() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ messageId, emoji }: { messageId: string; emoji: string }) => messageApi.react(messageId, emoji),
    onSuccess: (_, { messageId }) => {
      queryClient.invalidateQueries({ queryKey: [MESSAGES_QUERY_KEY, 'detail', messageId] });
      queryClient.invalidateQueries({ queryKey: [MESSAGES_QUERY_KEY, 'reactions', messageId] });
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to add reaction');
    },
  });
}

export function useRemoveReaction() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ messageId, emoji }: { messageId: string; emoji: string }) => messageApi.removeReaction(messageId, emoji),
    onSuccess: (_, { messageId }) => {
      queryClient.invalidateQueries({ queryKey: [MESSAGES_QUERY_KEY, 'detail', messageId] });
      queryClient.invalidateQueries({ queryKey: [MESSAGES_QUERY_KEY, 'reactions', messageId] });
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to remove reaction');
    },
  });
}

export function useMessageReactions(messageId: string | undefined) {
  return useQuery({
    queryKey: [MESSAGES_QUERY_KEY, 'reactions', messageId],
    queryFn: () => messageApi.getReactions(messageId!),
    enabled: !!messageId,
  });
}

export function useMarkMessageAsRead() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (messageId: string) => messageApi.markAsRead(messageId),
    onSuccess: (_, messageId) => {
      queryClient.invalidateQueries({ queryKey: [MESSAGES_QUERY_KEY, 'detail', messageId] });
      queryClient.invalidateQueries({ queryKey: [MESSAGES_QUERY_KEY, 'conversation'] });
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to mark as read');
    },
  });
}

export function useMessageStatus(messageId: string | undefined) {
  return useQuery({
    queryKey: [MESSAGES_QUERY_KEY, 'status', messageId],
    queryFn: () => messageApi.getStatus(messageId!),
    enabled: !!messageId,
    refetchInterval: 5000, // Poll for status updates
  });
}