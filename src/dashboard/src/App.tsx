import { Suspense, lazy } from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import { Toaster } from 'react-hot-toast';

import { Layout } from '@/components/layout/Layout';
import { AuthLayout } from '@/components/layout/AuthLayout';
import { ProtectedRoute } from '@/components/auth/ProtectedRoute';
import { AdminRoute } from '@/components/auth/AdminRoute';
import { LoadingSpinner } from '@/components/ui/LoadingSpinner';
import { PageWrapper } from '@/components/ui/PageWrapper';

// Auth pages
const Login = lazy(() => import('@/pages/auth/Login').then(m => ({ default: m.Login })));
const Register = lazy(() => import('@/pages/auth/Register').then(m => ({ default: m.Register })));
const ForgotPassword = lazy(() => import('@/pages/auth/ForgotPassword').then(m => ({ default: m.ForgotPassword })));
const ResetPassword = lazy(() => import('@/pages/auth/ResetPassword').then(m => ({ default: m.ResetPassword })));
const ApiKeys = lazy(() => import('@/pages/auth/ApiKeys').then(m => ({ default: m.ApiKeys })));

// Dashboard pages
const Overview = lazy(() => import('@/pages/dashboard/Overview').then(m => ({ default: m.Overview })));
const Contacts = lazy(() => import('@/pages/contacts/Contacts').then(m => ({ default: m.Contacts })));
const ContactDetail = lazy(() => import('@/pages/contacts/ContactDetail').then(m => ({ default: m.ContactDetail })));
const Chats = lazy(() => import('@/pages/chats/Chats').then(m => ({ default: m.Chats })));
const ChatDetail = lazy(() => import('@/pages/chats/ChatDetail').then(m => ({ default: m.ChatDetail })));
const Messages = lazy(() => import('@/pages/messages/Messages').then(m => ({ default: m.Messages })));
const MessageDetail = lazy(() => import('@/pages/messages/MessageDetail').then(m => ({ default: m.MessageDetail })));
const Media = lazy(() => import('@/pages/media/Media').then(m => ({ default: m.Media })));
const MediaDetail = lazy(() => import('@/pages/media/MediaDetail').then(m => ({ default: m.MediaDetail })));
const Ingestion = lazy(() => import('@/pages/ingestion/Ingestion').then(m => ({ default: m.Ingestion })));
const IngestionJobDetail = lazy(() => import('@/pages/ingestion/IngestionJobDetail').then(m => ({ default: m.IngestionJobDetail })));
const Search = lazy(() => import('@/pages/search/Search').then(m => ({ default: m.Search })));
const Analytics = lazy(() => import('@/pages/analytics/Analytics').then(m => ({ default: m.Analytics })));

// Settings pages
const Settings = lazy(() => import('@/pages/settings/Settings').then(m => ({ default: m.Settings })));
const UserManagement = lazy(() => import('@/pages/settings/UserManagement').then(m => ({ default: m.UserManagement })));
const Roles = lazy(() => import('@/pages/settings/Roles').then(m => ({ default: m.Roles })));
const Webhooks = lazy(() => import('@/pages/settings/Webhooks').then(m => ({ default: m.Webhooks })));

// Admin pages
const AdminTenants = lazy(() => import('@/pages/admin/Tenants').then(m => ({ default: m.Tenants })));
const AdminSystemHealth = lazy(() => import('@/pages/admin/SystemHealth').then(m => ({ default: m.SystemHealth })));
const AdminAuditLogs = lazy(() => import('@/pages/admin/AuditLogs').then(m => ({ default: m.AuditLogs })));

const LoadingFallback = () => (
  <div className="flex h-screen items-center justify-center">
    <LoadingSpinner size="lg" />
  </div>
);

function App() {
  return (
    <Suspense fallback={<LoadingFallback />}>
      <Routes>
        {/* Public routes */}
        <Route path="/login" element={<AuthLayout><Login /></AuthLayout>} />
        <Route path="/register" element={<AuthLayout><Register /></AuthLayout>} />
        <Route path="/forgot-password" element={<AuthLayout><ForgotPassword /></AuthLayout>} />
        <Route path="/reset-password" element={<AuthLayout><ResetPassword /></AuthLayout>} />

        {/* Protected routes */}
        <Route element={<ProtectedRoute><Layout /></ProtectedRoute>}>
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route path="dashboard" element={<Overview />} />

          {/* Contacts */}
          <Route path="contacts" element={<Contacts />} />
          <Route path="contacts/:id" element={<ContactDetail />} />

          {/* Chats */}
          <Route path="chats" element={<Chats />} />
          <Route path="chats/:id" element={<ChatDetail />} />

          {/* Messages */}
          <Route path="messages" element={<Messages />} />
          <Route path="messages/:id" element={<MessageDetail />} />

          {/* Media */}
          <Route path="media" element={<Media />} />
          <Route path="media/:id" element={<MediaDetail />} />

          {/* Ingestion */}
          <Route path="ingestion" element={<Ingestion />} />
          <Route path="ingestion/jobs/:id" element={<IngestionJobDetail />} />

          {/* Search */}
          <Route path="search" element={<Search />} />

          {/* Analytics */}
          <Route path="analytics" element={<Analytics />} />

          {/* Settings */}
          <Route path="settings" element={<Settings />} />
          <Route path="settings/users" element={<UserManagement />} />
          <Route path="settings/roles" element={<Roles />} />
          <Route path="settings/api-keys" element={<ApiKeys />} />
          <Route path="settings/webhooks" element={<Webhooks />} />

          {/* Admin routes */}
          <Route element={<AdminRoute />}>
            <Route path="admin/tenants" element={<AdminTenants />} />
            <Route path="admin/system-health" element={<AdminSystemHealth />} />
            <Route path="admin/audit-logs" element={<AdminAuditLogs />} />
          </Route>
        </Route>

        {/* Catch all */}
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Routes>
    </Suspense>
  );
}

export default App;