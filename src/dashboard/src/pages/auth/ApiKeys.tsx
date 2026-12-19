import { useState } from 'react';
import { Plus, Key, Trash2, RotateCcw, Eye, EyeOff, Copy, Check, AlertCircle } from 'lucide-react';
import { useApiKeys, useCreateApiKey, useDeleteApiKey, useRevokeApiKey, useRegenerateApiKey } from '@/hooks/useSettings';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Label } from '@/components/ui/Label';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter, DialogTrigger } from '@/components/ui/Dialog';
import { Table, TableHeader, TableBody, TableRow, TableHead, TableCell } from '@/components/ui/Table';
import { Badge } from '@/components/ui/Badge';
import { DropdownMenu, DropdownMenuTrigger, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator } from '@/components/ui/DropdownMenu';
import { formatDateTime } from '@/utils/format';
import { cn } from '@/utils/cn';
import toast from 'react-hot-toast';
import type { ApiKeyPermission } from '@/types';

const PERMISSIONS: { value: ApiKeyPermission; label: string; description: string }[] = [
  { value: 'contacts:read', label: 'Read Contacts', description: 'View contacts and their details' },
  { value: 'contacts:write', label: 'Write Contacts', description: 'Create, update, and delete contacts' },
  { value: 'chats:read', label: 'Read Chats', description: 'View chats and messages' },
  { value: 'chats:write', label: 'Write Chats', description: 'Create and manage chats' },
  { value: 'messages:read', label: 'Read Messages', description: 'View message history' },
  { value: 'messages:write', label: 'Write Messages', description: 'Send and manage messages' },
  { value: 'media:read', label: 'Read Media', description: 'View and download media' },
  { value: 'media:write', label: 'Write Media', description: 'Upload and manage media' },
  { value: 'ingestion:read', label: 'Read Ingestion', description: 'View ingestion connectors and jobs' },
  { value: 'ingestion:write', label: 'Write Ingestion', description: 'Manage ingestion connectors and trigger jobs' },
  { value: 'search:read', label: 'Search', description: 'Perform search queries' },
  { value: 'analytics:read', label: 'Analytics', description: 'View analytics and reports' },
  { value: 'webhooks:read', label: 'Read Webhooks', description: 'View webhook configurations' },
  { value: 'webhooks:write', label: 'Write Webhooks', description: 'Manage webhook configurations' },
  { value: 'admin:read', label: 'Admin Read', description: 'View admin settings (superadmin only)' },
  { value: 'admin:write', label: 'Admin Write', description: 'Manage admin settings (superadmin only)' },
];

export function ApiKeys() {
  const { data: apiKeys, isLoading, refetch } = useApiKeys();
  const createApiKey = useCreateApiKey();
  const deleteApiKey = useDeleteApiKey();
  const revokeApiKey = useRevokeApiKey();
  const regenerateApiKey = useRegenerateApiKey();

  const [showCreateDialog, setShowCreateDialog] = useState(false);
  const [newKeyName, setNewKeyName] = useState('');
  const [newKeyPermissions, setNewKeyPermissions] = useState<ApiKeyPermission[]>([]);
  const [newKeyExpiresAt, setNewKeyExpiresAt] = useState('');
  const [showKeyDialog, setShowKeyDialog] = useState<{ name: string; key: string } | null>(null);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const result = await createApiKey.mutateAsync({
        name: newKeyName,
        permissions: newKeyPermissions,
        expiresAt: newKeyExpiresAt || undefined,
      });
      setShowKeyDialog({ name: newKeyName, key: result.data.key });
      setShowCreateDialog(false);
      setNewKeyName('');
      setNewKeyPermissions([]);
      setNewKeyExpiresAt('');
      refetch();
    } catch (error) {
      // Error handled by mutation
    }
  };

  const handleDelete = async (id: string) => {
    if (confirm('Are you sure you want to delete this API key? This action cannot be undone.')) {
      try {
        await deleteApiKey.mutateAsync(id);
        refetch();
        toast.success('API key deleted');
      } catch (error) {
        // Error handled by mutation
      }
    }
  };

  const handleRevoke = async (id: string) => {
    if (confirm('Are you sure you want to revoke this API key? It will immediately stop working.')) {
      try {
        await revokeApiKey.mutateAsync(id);
        refetch();
        toast.success('API key revoked');
      } catch (error) {
        // Error handled by mutation
      }
    }
  };

  const handleRegenerate = async (id: string) => {
    if (confirm('Are you sure you want to regenerate this API key? The old key will stop working immediately.')) {
      try {
        const result = await regenerateApiKey.mutateAsync(id);
        setShowKeyDialog({ name: 'Regenerated Key', key: result.data.key });
        refetch();
      } catch (error) {
        // Error handled by mutation
      }
    }
  };

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    toast.success('Copied to clipboard');
  };

  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">API Keys</h1>
          <p className="text-muted-foreground">Manage your API keys for programmatic access</p>
        </div>
        <Dialog open={showCreateDialog} onOpenChange={setShowCreateDialog}>
          <DialogTrigger asChild>
            <Button>
              <Plus className="w-4 h-4 mr-2" />
              Create API Key
            </Button>
          </DialogTrigger>
          <DialogContent>
            <form onSubmit={handleCreate}>
              <DialogHeader>
                <DialogTitle>Create API Key</DialogTitle>
                <DialogDescription>
                  Generate a new API key for programmatic access. The key will only be shown once.
                </DialogDescription>
              </DialogHeader>
              <DialogContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="name">Name</Label>
                  <Input
                    id="name"
                    placeholder="My API Key"
                    value={newKeyName}
                    onChange={(e) => setNewKeyName(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-2">
                  <Label>Permissions</Label>
                  <div className="space-y-2 max-h-60 overflow-y-auto">
                    {PERMISSIONS.map((perm) => (
                      <label key={perm.value} className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={newKeyPermissions.includes(perm.value)}
                          onChange={(e) =>
                            setNewKeyPermissions(e.target.checked
                              ? [...newKeyPermissions, perm.value]
                              : newKeyPermissions.filter((p) => p !== perm.value))
                          }
                          className="w-4 h-4 rounded border-gray-300 text-primary focus:ring-primary"
                        />
                        <div>
                          <p className="text-sm font-medium">{perm.label}</p>
                          <p className="text-xs text-muted-foreground">{perm.description}</p>
                        </div>
                      </label>
                    ))}
                  </div>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="expiresAt">Expires At (Optional)</Label>
                  <Input
                    id="expiresAt"
                    type="datetime-local"
                    value={newKeyExpiresAt}
                    onChange={(e) => setNewKeyExpiresAt(e.target.value)}
                  />
                </div>
              </DialogContent>
              <DialogFooter>
                <Button type="button" variant="outline" onClick={() => setShowCreateDialog(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={createApiKey.isPending || newKeyPermissions.length === 0}>
                  {createApiKey.isPending ? 'Creating...' : 'Create API Key'}
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>
      </div>

      {showKeyDialog && (
        <Dialog open={true} onOpenChange={() => setShowKeyDialog(null)}>
          <DialogContent className="max-w-md">
            <DialogHeader>
              <DialogTitle>API Key Created</DialogTitle>
              <DialogDescription>
                This is the only time the key will be displayed. Make sure to copy and store it securely.
              </DialogDescription>
            </DialogHeader>
            <div className="space-y-4">
              <div className="relative">
                <Input
                  readOnly
                  value={showKeyDialog.key}
                  className="font-mono text-sm pr-10"
                />
                <button
                  type="button"
                  onClick={() => copyToClipboard(showKeyDialog.key)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-primary"
                >
                  <Copy className="w-4 h-4" />
                </button>
              </div>
              <p className="text-sm text-destructive flex items-center gap-2">
                <AlertCircle className="w-4 h-4" />
                Save this key now. It cannot be shown again.
              </p>
            </div>
            <DialogFooter>
              <Button onClick={() => setShowKeyDialog(null)}>I've copied the key</Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}

      <Card>
        <CardContent className="p-0">
          {apiKeys && apiKeys.length > 0 ? (
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Name</TableHead>
                    <TableHead>Prefix</TableHead>
                    <TableHead>Permissions</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Last Used</TableHead>
                    <TableHead>Expires</TableHead>
                    <TableHead className="text-right">Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {apiKeys.map((key) => (
                    <TableRow key={key.id}>
                      <TableCell className="font-medium">{key.name}</TableCell>
                      <TableCell>
                        <code className="px-2 py-1 bg-muted rounded text-sm font-mono">{key.prefix}****</code>
                      </TableCell>
                      <TableCell>
                        <div className="flex flex-wrap gap-1">
                          {key.permissions.slice(0, 3).map((p) => (
                            <Badge key={p} variant="secondary" className="text-xs">{p}</Badge>
                          ))}
                          {key.permissions.length > 3 && (
                            <Badge variant="outline" className="text-xs">+{key.permissions.length - 3}</Badge>
                          )}
                        </div>
                      </TableCell>
                      <TableCell>
                        <Badge variant={key.expiresAt && new Date(key.expiresAt) < new Date() ? 'destructive' : 'success'}>
                          {key.expiresAt && new Date(key.expiresAt) < new Date() ? 'Expired' : 'Active'}
                        </Badge>
                      </TableCell>
                      <TableCell>{key.lastUsedAt ? formatDateTime(key.lastUsedAt) : 'Never'}</TableCell>
                      <TableCell>{key.expiresAt ? formatDateTime(key.expiresAt) : 'Never'}</TableCell>
                      <TableCell className="text-right">
                        <DropdownMenu>
                          <DropdownMenuTrigger asChild>
                            <Button variant="ghost" size="icon" className="h-8 w-8">
                              <span className="w-4 h-4">⋮</span>
                            </Button>
                          </DropdownMenuTrigger>
                          <DropdownMenuContent align="end">
                            <DropdownMenuItem onClick={() => handleRegenerate(key.id)}>
                              <RotateCcw className="w-4 h-4 mr-2" />
                              Regenerate
                            </DropdownMenuItem>
                            <DropdownMenuItem onClick={() => handleRevoke(key.id)} className="text-destructive focus:text-destructive">
                              <Key className="w-4 h-4 mr-2" />
                              Revoke
                            </DropdownMenuItem>
                            <DropdownMenuSeparator />
                            <DropdownMenuItem onClick={() => handleDelete(key.id)} className="text-destructive focus:text-destructive">
                              <Trash2 className="w-4 h-4 mr-2" />
                              Delete
                            </DropdownMenuItem>
                          </DropdownMenuContent>
                        </DropdownMenu>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          ) : (
            <div className="py-12 text-center">
              <Key className="w-12 h-12 mx-auto text-muted-foreground mb-4" />
              <h3 className="text-lg font-medium mb-2">No API keys yet</h3>
              <p className="text-muted-foreground mb-4">Create your first API key to start integrating</p>
              <Button onClick={() => setShowCreateDialog(true)}>
                <Plus className="w-4 h-4 mr-2" />
                Create API Key
              </Button>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}