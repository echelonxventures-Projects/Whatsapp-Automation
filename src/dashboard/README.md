# WhatsApp Automation Platform - Dashboard

A modern React + TypeScript dashboard for the WhatsApp Automation Platform.

## Tech Stack

- **Framework**: React 18 + TypeScript + Vite
- **Styling**: Tailwind CSS + shadcn/ui components
- **State Management**: TanStack Query (React Query) + Zustand
- **Routing**: React Router v6
- **Charts**: Recharts
- **Icons**: Lucide React
- **Forms**: React Hook Form
- **Notifications**: React Hot Toast
- **Theming**: next-themes (dark/light mode)
- **Testing**: Vitest + React Testing Library
- **Documentation**: Storybook

## Project Structure

```
src/
├── components/
│   ├── ui/           # Reusable UI components (Button, Input, Card, etc.)
│   ├── layout/       # Layout components (Sidebar, Header, Layout)
│   └── auth/         # Auth-related components (ProtectedRoute, AdminRoute)
├── pages/
│   ├── auth/         # Authentication pages (Login, Register, etc.)
│   ├── dashboard/    # Dashboard overview
│   ├── contacts/     # Contact management
│   ├── chats/        # Chat management
│   ├── messages/     # Message management
│   ├── media/        # Media management
│   ├── ingestion/    # Ingestion pipeline
│   ├── search/       # Unified search
│   ├── analytics/    # Analytics & reporting
│   ├── settings/     # Settings (tenant, users, roles, webhooks, API keys)
│   └── admin/        # Admin pages (superadmin only)
├── hooks/            # Custom React hooks (TanStack Query wrappers)
├── store/            # Zustand stores (auth, ui, data, realtime)
├── api/              # API client and endpoints
├── utils/            # Utility functions
├── types/            # TypeScript types
└── styles/           # Global styles
```

## Getting Started

### Prerequisites

- Node.js 18+
- npm or yarn

### Installation

```bash
cd src/dashboard
npm install
```

### Development

```bash
npm run dev
```

The app will be available at `http://localhost:3000`.

### Building

```bash
npm run build
```

### Preview Production Build

```bash
npm run preview
```

### Linting

```bash
npm run lint
```

### Formatting

```bash
npm run format
```

### Testing

```bash
npm run test
npm run test:ui
npm run test:coverage
```

### Storybook

```bash
npm run storybook
npm run build-storybook
```

### Generate API Types

```bash
npm run generate:api
```

## Environment Variables

Copy `.env.example` to `.env` and configure:

```env
VITE_API_URL=http://localhost:8000/api
VITE_ENABLE_ANALYTICS=true
VITE_ENABLE_SEARCH=true
VITE_ENABLE_WEBHOOKS=true
VITE_DEFAULT_PAGE_SIZE=25
VITE_REALTIME_ENABLED=true
VITE_DEFAULT_THEME=system
```

## Docker

### Build

```bash
docker build -t whatsapp-dashboard .
```

### Run

```bash
docker run -p 80:80 whatsapp-dashboard
```

## Features

### Authentication
- Login/Register with email/password
- JWT token management with automatic refresh
- Forgot/Reset password flow
- API Key management

### Dashboard Overview
- Real-time statistics cards
- Message volume charts
- Contact growth tracking
- Ingestion performance monitoring
- Quick actions

### Contacts
- Searchable, sortable, paginated table
- Bulk actions (delete, tag)
- CSV import/export
- Contact detail view with profile, tags, custom fields

### Chats
- List with filters (type, archive, pin, mute)
- Chat detail with messages
- Archive/Pin/Mute actions
- Participant management

### Messages
- Advanced search with filters
- Conversation view
- Message reactions
- Forward messages

### Media
- Grid view with thumbnails
- Upload with progress
- Presigned URLs for secure access
- Metadata management

### Ingestion
- Connector management (WhatsApp Web, Business, Cloud, Twilio)
- Job monitoring with real-time progress
- Manual job triggering
- Schedule configuration

### Search
- Unified search across all entities
- Faceted filters
- Saved searches
- Search suggestions

### Analytics
- Message volume trends
- Contact growth charts
- Chat activity heatmaps
- Media type distribution
- Ingestion performance
- Top contacts/chats
- Response time analysis
- Exportable reports

### Settings
- Tenant configuration (branding, features, integrations, retention)
- User management with roles
- Role-based permissions
- API key management
- Webhook configuration with delivery tracking

### Admin (Superadmin only)
- Tenant management
- System health monitoring
- Audit logs

## Accessibility

- WCAG 2.1 AA compliant
- Keyboard navigation support
- ARIA attributes
- Focus management
- Screen reader support
- Skip links

## Internationalization

Ready for i18n with:
- Translation keys in components
- Date/number formatting via `date-fns`
- RTL support structure

## Code Quality

- TypeScript strict mode
- ESLint + Prettier
- React Hook Form validation
- TanStack Query for server state
- Optimistic updates
- Error boundaries

## Contributing

1. Follow the existing code style
2. Write tests for new features
3. Update documentation
4. Ensure accessibility compliance

## License

Proprietary - WhatsApp Automation Platform