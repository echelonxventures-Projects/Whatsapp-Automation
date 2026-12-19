import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useAuthStore } from '@/store/authStore';
import { authApi, userApi } from '@/api/endpoints';
import type { LoginForm, RegisterForm, ForgotPasswordForm, ResetPasswordForm, UserForm } from '@/types';
import toast from 'react-hot-toast';

export function useLogin() {
  const setAuth = useAuthStore((state) => state.setAuth);
  const setLoading = useAuthStore((state) => state.setLoading);
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: LoginForm) => authApi.login(data),
    onMutate: () => setLoading(true),
    onSuccess: (data) => {
      setAuth({
        user: data.data.user,
        tenant: data.data.user as any, // Will be replaced by tenant fetch
        accessToken: data.data.accessToken,
        refreshToken: data.data.refreshToken,
      });
      queryClient.invalidateQueries({ queryKey: ['user'] });
      toast.success('Welcome back!');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Login failed');
    },
    onSettled: () => setLoading(false),
  });
}

export function useRegister() {
  const setAuth = useAuthStore((state) => state.setAuth);
  const setLoading = useAuthStore((state) => state.setLoading);

  return useMutation({
    mutationFn: (data: RegisterForm) => authApi.register(data),
    onMutate: () => setLoading(true),
    onSuccess: (data) => {
      setAuth({
        user: data.data.user,
        tenant: data.data.user as any,
        accessToken: data.data.accessToken,
        refreshToken: data.data.refreshToken,
      });
      toast.success('Account created successfully!');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Registration failed');
    },
    onSettled: () => setLoading(false),
  });
}

export function useLogout() {
  const logout = useAuthStore((state) => state.logout);
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () => authApi.logout(),
    onSuccess: () => {
      queryClient.clear();
      logout();
      toast.success('Logged out successfully');
    },
    onError: () => {
      // Force logout even if API fails
      queryClient.clear();
      logout();
    },
  });
}

export function useForgotPassword() {
  return useMutation({
    mutationFn: (data: ForgotPasswordForm) => authApi.forgotPassword(data),
    onSuccess: () => {
      toast.success('Password reset email sent');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to send reset email');
    },
  });
}

export function useResetPassword() {
  return useMutation({
    mutationFn: (data: ResetPasswordForm) => authApi.resetPassword(data),
    onSuccess: () => {
      toast.success('Password reset successful');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to reset password');
    },
  });
}

export function useCurrentUser() {
  const isAuthenticated = useAuthStore((state) => state.isAuthenticated);

  return useQuery({
    queryKey: ['user', 'me'],
    queryFn: () => authApi.me(),
    enabled: isAuthenticated,
    staleTime: 1000 * 60 * 10, // 10 minutes
  });
}

export function useUpdateProfile() {
  const updateUser = useAuthStore((state) => state.updateUser);
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: Partial<UserForm>) => userApi.updateProfile(data),
    onSuccess: (data) => {
      updateUser(data.data);
      queryClient.invalidateQueries({ queryKey: ['user', 'me'] });
      toast.success('Profile updated');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to update profile');
    },
  });
}

export function useChangePassword() {
  return useMutation({
    mutationFn: (data: { currentPassword: string; newPassword: string }) => userApi.changePassword(data),
    onSuccess: () => {
      toast.success('Password changed successfully');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to change password');
    },
  });
}

export function useUpdatePreferences() {
  const updatePreferences = useAuthStore((state) => state.updatePreferences);
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: Partial<UserForm['preferences']>) => userApi.updatePreferences(data),
    onSuccess: (data) => {
      updatePreferences(data.data);
      queryClient.invalidateQueries({ queryKey: ['user', 'me'] });
      toast.success('Preferences updated');
    },
    onError: (error: any) => {
      toast.error(error.message || 'Failed to update preferences');
    },
  });
}