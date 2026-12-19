import { Link, useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { Mail, AlertCircle } from 'lucide-react';
import { useForgotPassword } from '@/hooks/useAuth';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Label } from '@/components/ui/Label';
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/Card';

interface ForgotPasswordForm {
  email: string;
}

export function ForgotPassword() {
  const navigate = useNavigate();
  const forgotPassword = useForgotPassword();

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<ForgotPasswordForm>();

  const onSubmit = handleSubmit(async (data) => {
    await forgotPassword.mutateAsync(data, {
      onSuccess: () => navigate('/login', { replace: true }),
    });
  });

  return (
    <form onSubmit={onSubmit} className="space-y-6">
      <CardHeader className="space-y-1">
        <CardTitle className="text-2xl font-bold">Forgot password</CardTitle>
        <CardDescription>Enter your email and we'll send you a reset link</CardDescription>
      </CardHeader>

      <CardContent className="space-y-4">
        <div className="space-y-2">
          <Label htmlFor="email">Email</Label>
          <div className="relative">
            <Mail className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
            <Input
              id="email"
              type="email"
              placeholder="you@example.com"
              className="pl-10"
              {...register('email', {
                required: 'Email is required',
                pattern: {
                  value: /^[^\s@]+@[^\s@]+\.[^\s@]+$/,
                  message: 'Invalid email address',
                },
              })}
              aria-invalid={errors.email ? 'true' : 'false'}
              disabled={forgotPassword.isPending}
            />
          </div>
          {errors.email && <p className="text-sm text-destructive" role="alert">{errors.email.message}</p>}
        </div>

        {forgotPassword.isError && (
          <div className="flex items-center gap-2 p-3 rounded-lg bg-destructive/10 text-destructive" role="alert">
            <AlertCircle className="w-4 h-4 flex-shrink-0" />
            <span className="text-sm">{forgotPassword.error?.message || 'Failed to send reset email. Please try again.'}</span>
          </div>
        )}

        <Button type="submit" className="w-full" disabled={forgotPassword.isPending}>
          {forgotPassword.isPending ? 'Sending...' : 'Send reset link'}
        </Button>
      </CardContent>

      <CardFooter className="flex flex-col space-y-4">
        <p className="text-center text-sm text-muted-foreground">
          Remember your password?{' '}
          <Link to="/login" className="text-primary hover:underline font-medium">
            Sign in
          </Link>
        </p>
      </CardFooter>
    </form>
  );
}