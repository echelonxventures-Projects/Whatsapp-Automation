import { Button } from './Button';
import { AlertCircle, RefreshCw } from 'lucide-react';

interface ErrorFallbackProps {
  error: Error;
  resetErrorBoundary: () => void;
}

export function ErrorFallback({ error, resetErrorBoundary }: ErrorFallbackProps) {
  return (
    <div className="flex min-h-[400px] flex-col items-center justify-center gap-4 p-6 text-center">
      <AlertCircle className="w-12 h-12 text-destructive" />
      <h2 className="text-xl font-semibold">Something went wrong</h2>
      <p className="text-muted-foreground max-w-md">
        {error.message || 'An unexpected error occurred. Please try again.'}
      </p>
      <div className="flex gap-2">
        <Button onClick={resetErrorBoundary} variant="primary">
          <RefreshCw className="w-4 h-4 mr-2" />
          Try again
        </Button>
        <Button onClick={() => window.location.reload()} variant="outline">
          Reload page
        </Button>
      </div>
      {process.env.NODE_ENV === 'development' && (
        <details className="mt-4 w-full max-w-md text-left">
          <summary className="cursor-pointer text-sm text-muted-foreground">Error details</summary>
          <pre className="mt-2 p-4 text-xs bg-muted rounded overflow-auto">
            {error.stack}
          </pre>
        </details>
      )}
    </div>
  );
}

export function GlobalErrorFallback() {
  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <div className="text-center">
        <h1 className="text-4xl font-bold">500</h1>
        <p className="mt-4 text-lg text-muted-foreground">Internal Server Error</p>
        <Button onClick={() => window.location.reload()} className="mt-6">
          Reload Application
        </Button>
      </div>
    </div>
  );
}