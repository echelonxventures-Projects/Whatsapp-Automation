import { Outlet } from 'react-router-dom';
import { cn } from '@/utils/cn';
import { ReactNode } from 'react';

interface AuthLayoutProps {
  children?: ReactNode;
}

export function AuthLayout({ children }: AuthLayoutProps) {
  return (
    <div className="min-h-screen flex">
      <div className="flex-1 flex items-center justify-center p-4">
        <div className="w-full max-w-md">
          <div className="text-center mb-8">
            <svg className="mx-auto w-12 h-12 text-primary" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z" />
            </svg>
            <h1 className="mt-4 text-2xl font-bold">WhatsApp Automation</h1>
            <p className="mt-2 text-muted-foreground">Platform Dashboard</p>
          </div>
          <div className="card">
            <div className="card-content p-6">
              {children}
              <Outlet />
            </div>
          </div>
          <p className="mt-6 text-center text-sm text-muted-foreground">
            © 2024 WhatsApp Automation Platform. All rights reserved.
          </p>
        </div>
      </div>
    </div>
  );
}