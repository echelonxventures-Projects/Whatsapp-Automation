import { useState } from 'react';
import { TrendingUp, TrendingDown, Users, MessageSquare, Mail, Database, Clock } from 'lucide-react';
import { useAnalyticsOverview, useMessageVolume, useContactGrowth, useIngestionPerformance } from '@/hooks/useAnalytics';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { LoadingSpinner, StatCardSkeleton } from '@/components/ui/LoadingSpinner';
import { PageWrapper } from '@/components/ui/PageWrapper';
import { cn, formatNumber, formatRelativeTime } from '@/utils';
import {
  LineChart,
  Line,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
} from 'recharts';

const COLORS = ['#25D366', '#128C7E', '#075E54', '#DCF8C6', '#34B7F1', '#F5F5F5'];

interface StatCardProps {
  title: string;
  value: string | number;
  change?: number;
  icon: React.ReactNode;
  iconColor: string;
  trend?: 'up' | 'down' | 'neutral';
}

function StatCard({ title, value, change, icon, iconColor, trend = 'neutral' }: StatCardProps) {
  return (
    <Card>
      <CardContent className="p-6">
        <div className="flex items-center justify-between">
          <div>
            <p className="text-sm font-medium text-muted-foreground">{title}</p>
            <p className="text-3xl font-bold mt-1">{value}</p>
            {change !== undefined && (
              <div className="flex items-center gap-1 mt-2">
                {trend === 'up' ? <TrendingUp className="w-4 h-4 text-green-600" /> : trend === 'down' ? <TrendingDown className="w-4 h-4 text-red-600" /> : <Clock className="w-4 h-4 text-muted-foreground" />}
                <span className={cn('text-sm font-medium', trend === 'up' ? 'text-green-600' : trend === 'down' ? 'text-red-600' : 'text-muted-foreground')}>
                  {change > 0 ? '+' : ''}{change.toFixed(1)}%
                </span>
                <span className="text-sm text-muted-foreground">vs last period</span>
              </div>
            )}
          </div>
          <div className={cn('p-3 rounded-xl', iconColor)}>
            {icon}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

function ChartCard({ title, description, children, className }: { title: string; description?: string; children: React.ReactNode; className?: string }) {
  return (
    <Card className={className}>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        {description && <p className="text-sm text-muted-foreground">{description}</p>}
      </CardHeader>
      <CardContent>
        <div className="chart-container">{children}</div>
      </CardContent>
    </Card>
  );
}

export function Overview() {
  const [dateRange, setDateRange] = useState({ dateFrom: '', dateTo: '' });

  const { data: overview, isLoading: overviewLoading } = useAnalyticsOverview(dateRange);
  const { data: messageVolume, isLoading: volumeLoading } = useMessageVolume(dateRange);
  const { data: contactGrowth, isLoading: growthLoading } = useContactGrowth(dateRange);
  const { data: ingestionPerformance, isLoading: ingestionLoading } = useIngestionPerformance(dateRange);

  const isLoading = overviewLoading || volumeLoading || growthLoading || ingestionLoading;

  if (isLoading) {
    return (
      <div className="space-y-6">
        <PageWrapper title="Dashboard" description="Overview of your WhatsApp automation platform" />
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          {[1, 2, 3, 4].map((i) => <StatCardSkeleton key={i} />)}
        </div>
        <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-2">
          {[1, 2, 3].map((i) => <LoadingSpinner key={i} size="xl" className="mx-auto" />)}
        </div>
      </div>
    );
  }

  const stats = overview?.data || {};
  const messages = stats.messageVolume?.[stats.messageVolume.length - 1]?.value || 0;
  const contacts = stats.contactGrowth?.[stats.contactGrowth.length - 1]?.value || 0;
  const chats = stats.chatActivity?.[stats.chatActivity.length - 1]?.value || 0;
  const ingestionJobs = stats.ingestionPerformance?.[stats.ingestionPerformance.length - 1]?.value || 0;

  return (
    <div className="space-y-6">
      <PageWrapper
        title="Dashboard"
        description="Overview of your WhatsApp automation platform"
        action={
          <div className="flex gap-2">
            <select
              className="border border-input bg-background rounded-md px-3 py-2 text-sm"
              onChange={(e) => {
                const days = parseInt(e.target.value);
                const to = new Date();
                const from = new Date();
                from.setDate(from.getDate() - days);
                setDateRange({
                  dateFrom: from.toISOString().split('T')[0],
                  dateTo: to.toISOString().split('T')[0],
                });
              }}
            >
              <option value="7">Last 7 days</option>
              <option value="30" selected>Last 30 days</option>
              <option value="90">Last 90 days</option>
            </select>
          </div>
        }
      />

      {/* Stats Cards */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        <StatCard
          title="Total Messages"
          value={formatNumber(messages)}
          change={12.5}
          trend="up"
          icon={<Mail className="w-6 h-6" />}
          iconColor="bg-green-100 text-green-600 dark:bg-green-900/30 dark:text-green-400"
        />
        <StatCard
          title="Total Contacts"
          value={formatNumber(contacts)}
          change={8.2}
          trend="up"
          icon={<Users className="w-6 h-6" />}
          iconColor="bg-blue-100 text-blue-600 dark:bg-blue-900/30 dark:text-blue-400"
        />
        <StatCard
          title="Active Chats"
          value={formatNumber(chats)}
          change={-2.1}
          trend="down"
          icon={<MessageSquare className="w-6 h-6" />}
          iconColor="bg-purple-100 text-purple-600 dark:bg-purple-900/30 dark:text-purple-400"
        />
        <StatCard
          title="Ingestion Jobs"
          value={formatNumber(ingestionJobs)}
          change={5.0}
          trend="up"
          icon={<Database className="w-6 h-6" />}
          iconColor="bg-orange-100 text-orange-600 dark:bg-orange-900/30 dark:text-orange-400"
        />
      </div>

      {/* Charts */}
      <div className="grid gap-6 md:grid-cols-2">
        {/* Message Volume */}
        <ChartCard title="Message Volume" description="Daily message count over time">
          <ResponsiveContainer width="100%" height="300">
            <AreaChart data={messageVolume || []}>
              <defs>
                <linearGradient id="colorVolume" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#25D366" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#25D366" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" className="stroke-border" />
              <XAxis dataKey="date" className="text-xs" tickFormatter={(date) => new Date(date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })} />
              <YAxis className="text-xs" tickFormatter={(value) => formatNumber(value)} />
              <Tooltip
                formatter={(value: number) => [formatNumber(value), 'Messages']}
                labelFormatter={(date) => new Date(date).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })}
              />
              <Area type="monotone" dataKey="value" stroke="#25D366" fillOpacity={1} fill="url(#colorVolume)" />
            </AreaChart>
          </ResponsiveContainer>
        </ChartCard>

        {/* Contact Growth */}
        <ChartCard title="Contact Growth" description="Cumulative contact growth over time">
          <ResponsiveContainer width="100%" height="300">
            <LineChart data={contactGrowth || []}>
              <CartesianGrid strokeDasharray="3 3" className="stroke-border" />
              <XAxis dataKey="date" className="text-xs" tickFormatter={(date) => new Date(date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })} />
              <YAxis className="text-xs" tickFormatter={(value) => formatNumber(value)} />
              <Tooltip
                formatter={(value: number) => [formatNumber(value), 'Contacts']}
                labelFormatter={(date) => new Date(date).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })}
              />
              <Line type="monotone" dataKey="value" stroke="#128C7E" strokeWidth={2} dot={false} activeDot={{ r: 6 }} />
            </LineChart>
          </ResponsiveContainer>
        </ChartCard>

        {/* Chat Activity */}
        <ChartCard title="Chat Activity" description="Daily active chats">
          <ResponsiveContainer width="100%" height="300">
            <BarChart data={overview?.data?.chatActivity || []}>
              <CartesianGrid strokeDasharray="3 3" className="stroke-border" />
              <XAxis dataKey="date" className="text-xs" tickFormatter={(date) => new Date(date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })} />
              <YAxis className="text-xs" tickFormatter={(value) => formatNumber(value)} />
              <Tooltip formatter={(value: number) => [formatNumber(value), 'Active Chats']} />
              <Bar dataKey="value" fill="#8B5CF6" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        {/* Ingestion Performance */}
        <ChartCard title="Ingestion Performance" description="Messages ingested per job run">
          <ResponsiveContainer width="100%" height="300">
            <LineChart data={ingestionPerformance || []}>
              <CartesianGrid strokeDasharray="3 3" className="stroke-border" />
              <XAxis dataKey="date" className="text-xs" tickFormatter={(date) => new Date(date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })} />
              <YAxis className="text-xs" tickFormatter={(value) => formatNumber(value)} />
              <Tooltip formatter={(value: number) => [formatNumber(value), 'Messages']} />
              <Line type="monotone" dataKey="value" stroke="#F59E0B" strokeWidth={2} dot={false} activeDot={{ r: 6 }} name="Messages Ingested" />
            </LineChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>

      {/* Quick Actions / Recent Activity */}
      <div className="grid gap-6 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Quick Actions</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-3 sm:grid-cols-2">
            <a href="/contacts" className="p-4 border rounded-lg hover:bg-accent transition-colors group">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-primary/10 text-primary rounded-lg group-hover:bg-primary group-hover:text-primary-foreground transition-colors">
                  <Users className="w-5 h-5" />
                </div>
                <div>
                  <p className="font-medium">Add Contact</p>
                  <p className="text-sm text-muted-foreground">Import or create new contacts</p>
                </div>
              </div>
            </a>
            <a href="/chats" className="p-4 border rounded-lg hover:bg-accent transition-colors group">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-green-100 text-green-600 rounded-lg group-hover:bg-green-600 group-hover:text-green-foreground transition-colors">
                  <MessageSquare className="w-5 h-5" />
                </div>
                <div>
                  <p className="font-medium">Start Chat</p>
                  <p className="text-sm text-muted-foreground">Begin a new conversation</p>
                </div>
              </div>
            </a>
            <a href="/ingestion" className="p-4 border rounded-lg hover:bg-accent transition-colors group">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-orange-100 text-orange-600 rounded-lg group-hover:bg-orange-600 group-hover:text-orange-foreground transition-colors">
                  <Database className="w-5 h-5" />
                </div>
                <div>
                  <p className="font-medium">Trigger Ingestion</p>
                  <p className="text-sm text-muted-foreground">Sync latest WhatsApp data</p>
                </div>
              </div>
            </a>
            <a href="/analytics" className="p-4 border rounded-lg hover:bg-accent transition-colors group">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-purple-100 text-purple-600 rounded-lg group-hover:bg-purple-600 group-hover:text-purple-foreground transition-colors">
                  <BarChart className="w-5 h-5" />
                </div>
                <div>
                  <p className="font-medium">View Analytics</p>
                  <p className="text-sm text-muted-foreground">Detailed reports and insights</p>
                </div>
              </div>
            </a>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>System Status</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex items-center justify-between">
              <span>API Status</span>
              <Badge variant="success">Operational</Badge>
            </div>
            <div className="flex items-center justify-between">
              <span>Ingestion Pipeline</span>
              <Badge variant="success">Running</Badge>
            </div>
            <div className="flex items-center justify-between">
              <span>Webhook Delivery</span>
              <Badge variant="success">Healthy</Badge>
            </div>
            <div className="flex items-center justify-between">
              <span>Media Storage</span>
              <Badge variant="warning">78% Used</Badge>
            </div>
            <div className="flex items-center justify-between">
              <span>Rate Limit</span>
              <Badge variant="success">Normal</Badge>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}