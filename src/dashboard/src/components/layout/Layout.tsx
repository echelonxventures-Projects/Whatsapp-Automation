import { Outlet, NavLink, useLocation } from 'react-router-dom';
import { useState } from 'react';
import { cn } from '@/utils/cn';
import { Sidebar } from './Sidebar';
import { Header } from './Header';
import { MobileSidebar } from './MobileSidebar';
import { useUIStore } from '@/store/uiStore';
import { useAuthStore } from '@/store/authStore';

export function Layout() {
  const location = useLocation();
  const { sidebarCollapsed, mobileSidebarOpen, setMobileSidebarOpen, sidebarOpen, setSidebarOpen } = useUIStore();
  const { user } = useAuthStore();
  const [mounted, setMounted] = useState(false);

  // Handle mobile sidebar close on route change
  if (mounted && mobileSidebarOpen) {
    setMobileSidebarOpen(false);
  }

  if (!mounted) {
    setMounted(true);
    return null;
  }

  return (
    <div className="min-h-screen bg-background flex">
      {/* Mobile sidebar overlay */}
      <MobileSidebar isOpen={mobileSidebarOpen} onClose={() => setMobileSidebarOpen(false)} />

      {/* Desktop sidebar */}
      <aside
        className={cn(
          'fixed inset-y-0 left-0 z-40 transition-all duration-300 ease-in-out bg-card border-r border-border',
          'lg:translate-x-0',
          sidebarCollapsed ? 'w-16' : 'w-64',
          !sidebarOpen && 'hidden lg:block'
        )}
        aria-label="Main navigation"
      >
        <Sidebar collapsed={sidebarCollapsed} />
      </aside>

      {/* Main content */}
      <div
        className={cn(
          'flex-1 flex flex-col min-w-0 transition-all duration-300',
          sidebarCollapsed ? 'lg:ml-16' : 'lg:ml-64'
        )}
      >
        <Header onMenuClick={() => setMobileSidebarOpen(true)} user={user} />

        <main
          className="flex-1 overflow-y-auto"
          id="main-content"
          role="main"
          tabIndex={-1}
        >
          <div className="container py-6">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}