import { useState } from 'react';
import { Plus, Search, MoreHorizontal, Trash2, Edit, RotateCcw, CheckCircle, XCircle, ExternalLink } from 'lucide-react';
import { useWebhooks, useCreateWebhook, useUpdateWebhook, useDeleteWebhook, useTestWebhook, useWebhookDeliveries, useRetryWebhookDelivery } from '@/hooks/useSettings';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Label } from '@/components/ui/Label';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card';
import { Table, TableHeader, TableBody, TableRow, TableHead, TableCell } from '@/components/ui/Table';
import { Badge } from '@/components/ui/Badge';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter, DialogTrigger } from '@/components/ui/Dialog';
import { DropdownMenu, DropdownMenuTrigger, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator } from '@/components/ui/DropdownMenu';
import { Select, SelectTrigger, SelectValue, SelectContent, SelectItem } from '@/components/ui/Select';
import { Tabs, TabsList, TabsTrigger, TabsContent } from '@/components/ui/Tabs';
import { formatDateTime, cn } from '@/utils';
import { PageWrapper } from '@/components/ui/PageWrapper';
import { LoadingSpinner, TableSkeleton } from '@/components/ui/LoadingSpinner';
import toast from 'react-hot-toast';
import type { WebhookEvent } from '@/types';

const EVENTS: { value: WebhookEvent; label: string }[] = [
  { value: 'message.created', label: 'Message Created' },
  { value: 'message.updated', label: 'Message Updated' },
  { value: 'message.deleted', label: 'Message Deleted' },
  { value: 'contact.created', label: 'Contact Created' },
  { value: 'contact.updated', label: 'Contact Updated' },
  { value: 'contact.deleted', label: 'Contact Deleted' },
  { value: 'chat.created', label: 'Chat Created' },
  { value: 'chat.updated', label: 'Chat Updated' },
  { value: 'chat.archived', label: 'Chat Archived' },
  { value: 'media.created', label: 'Media Created' },
  { value: 'media.deleted', label: 'Media Deleted' },
  { value: 'ingestion.started', label: 'Ingestion Started' },
  { value: 'ingestion.completed', label: 'Ingestion Completed' },
  { value: 'ingestion.failed', label: 'Ingestion Failed' },
];

export function Webhooks() {
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const pageSize = 25;

  const { data: webhooksData, isLoading, refetch } = useWebhooks();
  const createWebhook = useCreateWebhook();
  const updateWebhook = useUpdateWebhook();
  const deleteWebhook = useDeleteWebhook();
  const testWebhook = useTestWebhook();

  const webhooks = webhooksData || [];
  const total = webhooks.length;

  const [showCreateDialog, setShowCreateDialog] = useState(false);
  const [editingWebhook, setEditingWebhook] = useState<typeof webhooks[0] | null>(null);
  const [viewingDeliveries, setViewingDeliveries] = useState<typeof webhooks[0] | null>(null);
  const [formData, setFormData] = useState({
    name: '',
    url: '',
    events: [] as WebhookEvent[],
    isActive: true,
    retryPolicy: { maxRetries: 3, initialDelayMs: 1000, maxDelayMs: 300000, backoffMultiplier: 2 },
    headers: {} as Record<string, string>,
  });

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      if (editingWebhook) {
        await updateWebhook.mutateAsync({ id: editingWebhook.id, data: formData });
        toast.success('Webhook updated');
      } else {
        await createWebhook.mutateAsync(formData);
        toast.success('Webhook created');
      }
      setShowCreateDialog(false);
      setEditingWebhook(null);
      resetForm();
      refetch();
    } catch {
      // Error handled by mutation
    }
  };

  const handleEdit = (webhook: typeof webhooks[0]) => {
    setEditingWebhook(webhook);
    setFormData({
      name: webhook.name,
      url: webhook.url,
      events: webhook.events,
      isActive: webhook.isActive,
      retryPolicy: webhook.retryPolicy,
      headers: webhook.headers,
    });
    setShowCreateDialog(true);
  };

  const handleDelete = async (id: string) => {
    if (confirm('Are you sure you want to delete this webhook?')) {
      await deleteWebhook.mutateAsync(id);
      refetch();
    }
  };

  const handleTest = async (id: string) => {
    await testWebhook.mutateAsync(id);
  };

  const handleViewDeliveries = (webhook: typeof webhooks[0]) => {
    setViewingDeliveries(webhook);
  };

  const resetForm = () => {
    setFormData({
      name: '',
      url: '',
      events: [],
      isActive: true,
      retryPolicy: { maxRetries: 3, initialDelayMs: 1000, maxDelayMs: 300000, backoffMultiplier: 2 },
      headers: {},
    });
  };

  const openCreateDialog = () => {
    setEditingWebhook(null);
    resetForm();
    setShowCreateDialog(true);
  };

  const toggleEvent = (event: WebhookEvent) => {
    setFormData({
      ...formData,
      events: formData.events.includes(event)
        ? formData.events.filter((e) => e !== event)
        : [...formData.events, event],
    });
  };

  return (
    <div className="space-y-6">
      <PageWrapper
        title="Webhooks"
        description="Configure webhook endpoints for real-time notifications"
        action={
          <Button onClick={openCreateDialog}>
            <Plus className="w-4 h-4 mr-2" />
            Create Webhook
          </Button>
        }
      />

      <Card>
        <CardContent className="p-0">
          {isLoading ? (
            <TableSkeleton rows={5} columns={6} />
          ) : (
            <>
              <div className="overflow-x-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Name</TableHead>
                      <TableHead>URL</TableHead>
                      <TableHead>Events</TableHead>
                      <TableHead>Status</TableHead>
                      <TableHead>Last Triggered</TableHead>
                      <TableHead className="w-48">Actions</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {webhooks.length > 0 ? (
                      webhooks.map((webhook) => (
                        <TableRow key={webhook.id}>
                          <TableCell className="font-medium">{webhook.name}</TableCell>
                          <TableCell>
                            <a href={webhook.url} target="_blank" rel="noopener noreferrer" className="flex items-center gap-1 text-primary hover:underline">
                              <ExternalLink className="w-3 h-3" />
                              {webhook.url.length > 40 ? webhook.url.substring(0, 40) + '...' : webhook.url}
                            </a>
                          </TableCell>
                          <TableCell>
                            <div className="flex flex-wrap gap-1">
                              {webhook.events.slice(0, 3).map((e) => (
                                <Badge key={e} variant="secondary" className="text-xs">{e}</Badge>
                              ))}
                              {webhook.events.length > 3 && (
                                <Badge variant="outline" className="text-xs">+{webhook.events.length - 3}</Badge>
                              )}
                            </div>
                          </TableCell>
                          <TableCell>
                            <Badge variant={webhook.isActive ? 'success' : 'secondary'}>
                              {webhook.isActive ? 'Active' : 'Inactive'}
                            </Badge>
                            {webhook.failureCount > 0 && (
                              <Badge variant="destructive" className="ml-1">{webhook.failureCount} failures</Badge>
                            )}
                          </TableCell>
                          <TableCell>{webhook.lastTriggeredAt ? formatDateTime(webhook.lastTriggeredAt) : 'Never'}</TableCell>
                          <TableCell>
                            <DropdownMenu>
                              <DropdownMenuTrigger asChild>
                                <Button variant="ghost" size="icon" className="h-8 w-8">
                                  <MoreHorizontal className="w-4 h-4" />
                                </Button>
                              </DropdownMenuTrigger>
                              <DropdownMenuContent align="end">
                                <DropdownMenuItem onClick={() => handleEdit(webhook)}>
                                  <Edit className="w-4 h-4 mr-2" />
                                  Edit
                                </DropdownMenuItem>
                                <DropdownMenuItem onClick={() => handleTest(webhook.id)}>
                                  <RotateCcw className="w-4 h-4 mr-2" />
                                  Test
                                </DropdownMenuItem>
                                <DropdownMenuItem onClick={() => handleViewDeliveries(webhook)}>
                                  <CheckCircle className="w-4 h-4 mr-2 text-green-600" />
                                  View Deliveries
                                </DropdownMenuItem>
                                <DropdownMenuSeparator />
                                <DropdownMenuItem
                                  onClick={() => handleDelete(webhook.id)}
                                  className="text-destructive focus:text-destructive"
                                >
                                  <Trash2 className="w-4 h-4 mr-2" />
                                  Delete
                                </DropdownMenuItem>
                              </DropdownMenuContent>
                            </DropdownMenu>
                          </TableCell>
                        </TableRow>
                      ))
                    ) : (
                      <TableRow>
                        <TableCell colSpan={6} className="text-center py-12 text-muted-foreground">
                          No webhooks configured
                        </TableCell>
                      </TableRow>
                    )}
                  </TableBody>
                </Table>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      {/* Create/Edit Dialog */}
      <Dialog open={showCreateDialog} onOpenChange={setShowCreateDialog}>
        <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
          <form onSubmit={handleSubmit}>
            <DialogHeader>
              <DialogTitle>{editingWebhook ? 'Edit Webhook' : 'Create Webhook'}</DialogTitle>
              <DialogDescription>{editingWebhook ? 'Update webhook configuration' : 'Create a new webhook endpoint'}</DialogDescription>
            </DialogHeader>
            <DialogContent className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="name">Name</Label>
                <Input id="name" value={formData.name} onChange={(e) => setFormData({ ...formData, name: e.target.value })} required />
              </div>
              <div className="space-y-2">
                <Label htmlFor="url">URL</Label>
                <Input id="url" type="url" value={formData.url} onChange={(e) => setFormData({ ...formData, url: e.target.value })} required placeholder="https://example.com/webhook" />
              </div>
              <div className="space-y-2">
                <Label>Events</Label>
                <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3 max-h-60 overflow-y-auto p-4 border rounded-md">
                  {EVENTS.map((event) => (
                    <label key={event.value} className="flex items-center gap-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={formData.events.includes(event.value)}
                        onChange={() => toggleEvent(event.value)}
                        className="w-4 h-4 rounded border-gray-300 text-primary focus:ring-primary"
                      />
                      <span className="text-sm">{event.label}</span>
                    </label>
                  ))}
                </div>
              </div>
              <div className="flex items-center gap-2">
                <input
                  type="checkbox"
                  id="isActive"
                  checked={formData.isActive}
                  onChange={(e) => setFormData({ ...formData, isActive: e.target.checked })}
                  className="w-4 h-4 rounded border-gray-300 text-primary focus:ring-primary"
                />
                <Label htmlFor="isActive" className="cursor-pointer">Active</Label>
              </div>
              <div className="space-y-2">
                <Label>Retry Policy</Label>
                <div className="grid gap-4 sm:grid-cols-4">
                  <div className="space-y-1">
                    <Label htmlFor="maxRetries">Max Retries</Label>
                    <Input id="maxRetries" type="number" value={formData.retryPolicy.maxRetries} onChange={(e) => setFormData({ ...formData, retryPolicy: { ...formData.retryPolicy, maxRetries: parseInt(e.target.value) } })} min="0" max="10" />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="initialDelay">Initial Delay (ms)</Label>
                    <Input id="initialDelay" type="number" value={formData.retryPolicy.initialDelayMs} onChange={(e) => setFormData({ ...formData, retryPolicy: { ...formData.retryPolicy, initialDelayMs: parseInt(e.target.value) } })} min="100" />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="maxDelay">Max Delay (ms)</Label>
                    <Input id="maxDelay" type="number" value={formData.retryPolicy.maxDelayMs} onChange={(e) => setFormData({ ...formData, retryPolicy: { ...formData.retryPolicy, maxDelayMs: parseInt(e.target.value) } })} min="1000" />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="backoff">Backoff Multiplier</Label>
                    <Input id="backoff" type="number" step="0.1" value={formData.retryPolicy.backoffMultiplier} onChange={(e) => setFormData({ ...formData, retryPolicy: { ...formData.retryPolicy, backoffMultiplier: parseFloat(e.target.value) } })} min="1" max="5" />
                  </div>
                </div>
              </div>
            </DialogContent>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setShowCreateDialog(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={createWebhook.isPending || updateWebhook.isPending}>
                {editingWebhook ? (updateWebhook.isPending ? 'Updating...' : 'Update') : (createWebhook.isPending ? 'Creating...' : 'Create')}
              </Button>
            </DialogFooter          />
          </form>
        </DialogContent>
      </Dialog>

      {/* Deliveries Dialog */}
      {viewingDeliveries && (
        <Dialog open={true} onOpenChange={() => setViewingDeliveries(null)} className="max-w-4xl">
          <DialogContent className="max-h-[80vh] overflow-y-auto">
            <DialogHeader>
              <DialogTitle>Deliveries for {viewingDeliveries.name}</DialogTitle>
              <DialogDescription>Recent webhook delivery attempts</DialogDescription>
            </DialogHeader>
            <Tabs defaultValue="all">
              <TabsList>
                <TabsTrigger value="all">All</TabsTrigger>
                <TabsTrigger value="success">Success</TabsTrigger>
                <TabsTrigger value="failed">Failed</TabsTrigger>
              </TabsList>
              <TabsContent value="all">
                <WebhookDeliveriesTable webhookId={viewingDeliveries.id} />
              </TabsContent>
              <TabsContent value="success">
                <WebhookDeliveriesTable webhookId={viewingDeliveries.id} status={200} />
              </TabsContent>
              <TabsContent value="failed">
                <WebhookDeliveriesTable webhookId={viewingDeliveries.id} status={500} />
              </TabsContent>
            </Tabs>
          </DialogContent>
        </Dialog>
      )}
    </div>
  );
}

function WebhookDeliveriesTable({ webhookId, status }: { webhookId: string; status?: number }) {
  const { data: deliveriesData, isLoading } = useWebhookDeliveries(webhookId);
  const retryDelivery = useRetryWebhookDelivery();

  const deliveries = deliveriesData?.data || [];

  return (
    <div className="overflow-x-auto">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Status</TableHead>
            <TableHead>Timestamp</TableHead>
            <TableHead>Response</TableHead>
            <TableHead className="w-40">Actions</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {deliveries.length > 0 ? (
            deliveries
              .filter((d) => status ? d.status === status : true)
              .map((delivery) => (
                <TableRow key={delivery.id}>
                  <TableCell>
                    <Badge variant={delivery.status >= 200 && delivery.status < 300 ? 'success' : 'destructive'}>
                      {delivery.status}
                    </Badge>
                  </TableCell>
                  <TableCell>{formatDateTime(delivery.timestamp)}</TableCell>
                  <TableCell>
                    <pre className="text-xs font-mono max-w-xs overflow-hidden text-ellipsis whitespace-nowrap">
                      {JSON.stringify(delivery.response || {})}
                    </pre>
                  </TableCell>
                  <TableCell>
                    {delivery.status >= 400 && (
                      <Button variant="outline" size="sm" onClick={() => retryDelivery.mutate({ webhookId, deliveryId: delivery.id })}>
                        <RotateCcw className="w-4 h-4 mr-2" />
                        Retry
                      </Button>
                    )}
                  </TableCell>
                </TableRow>
              ))
          ) : (
            <TableRow>
              <TableCell colSpan={4} className="text-center py-12 text-muted-foreground">
                No deliveries found
              </TableCell>
            </TableRow>
          )}
        </TableBody>
      </Table>
    </div>
  );
}