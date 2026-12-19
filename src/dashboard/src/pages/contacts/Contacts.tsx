import { useState, useMemo } from 'react';
import { Search, Plus, Filter, Download, Upload, Trash2, Tag, MoreHorizontal } from 'lucide-react';
import { useContacts, useContactTags, useDeleteContact, useBulkDeleteContacts, useExportContacts, useImportContacts, useAddContactTag, useRemoveContactTag } from '@/hooks/useContacts';
import { useDataStore } from '@/store/dataStore';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Label } from '@/components/ui/Label';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card';
import { Table, TableHeader, TableBody, TableRow, TableHead, TableCell } from '@/components/ui/Table';
import { Badge } from '@/components/ui/Badge';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter, DialogTrigger } from '@/components/ui/Dialog';
import { DropdownMenu, DropdownMenuTrigger, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuCheckboxItem } from '@/components/ui/DropdownMenu';
import { Select, SelectTrigger, SelectValue, SelectContent, SelectItem } from '@/components/ui/Select';
import { Pagination } from '@/components/ui/Pagination';
import { formatPhoneNumber, formatRelativeTime, cn } from '@/utils';
import { LoadingSpinner, TableSkeleton } from '@/components/ui/LoadingSpinner';
import { PageWrapper } from '@/components/ui/PageWrapper';
import toast from 'react-hot-toast';
import type { Contact, ContactStatus, ContactFilters } from '@/types';

const STATUS_OPTIONS: { value: ContactStatus; label: string }[] = [
  { value: 'active', label: 'Active' },
  { value: 'inactive', label: 'Inactive' },
  { value: 'blocked', label: 'Blocked' },
  { value: 'opted_out', label: 'Opted Out' },
];

const STATUS_COLORS: Record<ContactStatus, string> = {
  active: 'success',
  inactive: 'secondary',
  blocked: 'destructive',
  opted_out: 'warning',
};

export function Contacts() {
  const { selectedMediaIds, setSelectedMediaIds, clearMediaSelection, contactFilters, setContactFilters, tableStates, setTableState, getTableState } = useDataStore();
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<ContactStatus[]>([]);
  const [tagFilter, setTagFilter] = useState<string[]>([]);
  const [showFilters, setShowFilters] = useState(false);

  const savedState = getTableState('contacts') || { page: 1, pageSize: 25 };
  const [page, setPage] = useState(savedState.page);
  const [pageSize, setPageSize] = useState(savedState.pageSize);

  const filters: ContactFilters = useMemo(() => ({
    page,
    pageSize,
    search: search || undefined,
    status: statusFilter.length > 0 ? statusFilter : undefined,
    tags: tagFilter.length > 0 ? tagFilter : undefined,
    sortBy: savedState.sortBy,
    sortOrder: savedState.sortOrder,
  }), [page, pageSize, search, statusFilter, tagFilter, savedState.sortBy, savedState.sortOrder]);

  const { data: contactsData, isLoading, refetch } = useContacts(filters);
  const { data: tags } = useContactTags();
  const deleteContact = useDeleteContact();
  const bulkDeleteContacts = useBulkDeleteContacts();
  const exportContacts = useExportContacts();
  const importContacts = useImportContacts();
  const addTag = useAddTag();
  const removeTag = useRemoveTag();

  const contacts = contactsData?.data || [];
  const total = contactsData?.meta?.total || 0;
  const totalPages = contactsData?.meta?.totalPages || 0;

  const selectedContacts = contacts.filter((c) => selectedMediaIds.includes(c.id));

  const handleSelectionChange = (contactId: string, selected: boolean) => {
    if (selected) {
      setSelectedMediaIds([...selectedMediaIds, contactId]);
    } else {
      setSelectedMediaIds(selectedMediaIds.filter((id) => id !== contactId));
    }
  };

  const handleSelectAll = (selected: boolean) => {
    if (selected) {
      setSelectedMediaIds(contacts.map((c) => c.id));
    } else {
      clearMediaSelection();
    }
  };

  const handleBulkDelete = async () => {
    if (selectedContacts.length === 0) return;
    if (confirm(`Delete ${selectedContacts.length} contact(s)?`)) {
      await bulkDeleteContacts.mutateAsync(selectedContacts.map((c) => c.id));
      clearMediaSelection();
      refetch();
    }
  };

  const handleExport = async () => {
    try {
      await exportContacts.mutateAsync(filters);
      toast.success('Export started');
    } catch {
      toast.error('Export failed');
    }
  };

  const handleImport = async (file: File) => {
    try {
      await importContacts.mutateAsync(file);
      refetch();
    } catch {
      // Error handled by mutation
    }
  };

  const handleTagAdd = async (contactId: string, tag: string) => {
    await addTag.mutateAsync({ id: contactId, tag });
    refetch();
  };

  const handleTagRemove = async (contactId: string, tag: string) => {
    await removeTag.mutateAsync({ id: contactId, tag });
    refetch();
  };

  return (
    <div className="space-y-6">
      <PageWrapper
        title="Contacts"
        description="Manage your WhatsApp contacts"
        action={
          <div className="flex gap-2">
            <Dialog>
              <DialogTrigger asChild>
                <Button variant="outline">
                  <Upload className="w-4 h-4 mr-2" />
                  Import
                </Button>
              </DialogTrigger>
              <DialogContent>
                <DialogHeader>
                  <DialogTitle>Import Contacts</DialogTitle>
                  <DialogDescription>Upload a CSV file to import contacts</DialogDescription>
                </DialogHeader>
                <div className="p-4 border rounded-lg bg-muted/50">
                  <input
                    type="file"
                    accept=".csv"
                    onChange={(e) => e.target.files?.[0] && handleImport(e.target.files[0])}
                    className="w-full"
                  />
                  <p className="text-sm text-muted-foreground mt-2">CSV format: phone_number,name,email,tags</p>
                </div>
              </DialogContent>
            </Dialog>
            <Button onClick={() => exportContacts.mutate(filters)}>
              <Download className="w-4 h-4 mr-2" />
              Export
            </Button>
            <Button>
              <Plus className="w-4 h-4 mr-2" />
              Add Contact
            </Button>
          </div>
        }
      />

      {/* Search and Filters */}
      <Card>
        <CardContent className="p-4">
          <div className="flex flex-col sm:flex-row gap-4">
            <div className="relative flex-1">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
              <Input
                placeholder="Search contacts..."
                value={search}
                onChange={(e) => { setSearch(e.target.value); setPage(1); }}
                className="pl-10"
              />
            </div>
            <Button variant="outline" onClick={() => setShowFilters(!showFilters)}>
              <Filter className="w-4 h-4 mr-2" />
              Filters
            </Button>
          </div>

          {showFilters && (
            <div className="mt-4 flex flex-wrap gap-4">
              <div className="flex items-center gap-2">
                <Label htmlFor="status-filter">Status:</Label>
                <Select>
                  <SelectTrigger id="status-filter" className="w-[180px]">
                    <SelectValue placeholder="All statuses" />
                  </SelectTrigger>
                  <SelectContent>
                    {STATUS_OPTIONS.map((opt) => (
                      <SelectItem key={opt.value} value={opt.value}>{opt.label}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="flex items-center gap-2">
                <Label htmlFor="tag-filter">Tags:</Label>
                <Select>
                  <SelectTrigger id="tag-filter" className="w-[200px]">
                    <SelectValue placeholder="All tags" />
                  </SelectTrigger>
                  <SelectContent>
                    {tags?.map((tag) => (
                      <SelectItem key={tag} value={tag}>{tag}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Bulk Actions Bar */}
      {selectedContacts.length > 0 && (
        <Card className="border-primary bg-primary/5">
          <CardContent className="flex flex-col sm:flex-row items-center justify-between gap-4 p-4">
            <span className="font-medium">{selectedContacts.length} contact(s) selected</span>
            <div className="flex gap-2">
              <Button variant="outline" size="sm" onClick={handleBulkDelete}>
                <Trash2 className="w-4 h-4 mr-2" />
                Delete
              </Button>
              <Button variant="ghost" size="sm" onClick={() => clearMediaSelection()}>
                Clear selection
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Contacts Table */}
      <Card>
        <CardContent className="p-0">
          {isLoading ? (
            <TableSkeleton rows={pageSize} columns={7} />
          ) : (
            <>
              <div className="overflow-x-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-12">
                        <input
                          type="checkbox"
                          checked={contacts.length > 0 && contacts.every((c) => selectedMediaIds.includes(c.id))}
                          onChange={(e) => handleSelectAll(e.target.checked)}
                          className="w-4 h-4 rounded border-gray-300 text-primary focus:ring-primary"
                        />
                      </TableHead>
                      <TableHead>Name</TableHead>
                      <TableHead>Phone</TableHead>
                      <TableHead>Status</TableHead>
                      <TableHead>Tags</TableHead>
                      <TableHead>Chats</TableHead>
                      <TableHead>Last Activity</TableHead>
                      <TableHead className="w-40">Actions</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {contacts.length > 0 ? (
                      contacts.map((contact) => (
                        <TableRow key={contact.id}>
                          <TableCell>
                            <input
                              type="checkbox"
                              checked={selectedMediaIds.includes(contact.id)}
                              onChange={(e) => handleSelectionChange(contact.id, e.target.checked)}
                              className="w-4 h-4 rounded border-gray-300 text-primary focus:ring-primary"
                            />
                          </TableCell>
                          <TableCell className="font-medium">{contact.name || 'Unknown'}</TableCell>
                          <TableCell>{formatPhoneNumber(contact.phoneNumber)}</TableCell>
                          <TableCell>
                            <Badge variant={STATUS_COLORS[contact.status]}>
                              {contact.status.replace('_', ' ')}
                            </Badge>
                          </TableCell>
                          <TableCell>
                            <div className="flex flex-wrap gap-1">
                              {contact.tags.slice(0, 3).map((tag) => (
                                <Badge key={tag} variant="secondary" className="text-xs">{tag}</Badge>
                              ))}
                              {contact.tags.length > 3 && (
                                <Badge variant="outline" className="text-xs">+{contact.tags.length - 3}</Badge>
                              )}
                            </div>
                          </TableCell>
                          <TableCell>{contact._count?.chats || 0}</TableCell>
                          <TableCell>{contact.lastMessageAt ? formatRelativeTime(contact.lastMessageAt) : 'Never'}</TableCell>
                          <TableCell>
                            <DropdownMenu>
                              <DropdownMenuTrigger asChild>
                                <Button variant="ghost" size="icon" className="h-8 w-8">
                                  <MoreHorizontal className="w-4 h-4" />
                                </Button>
                              </DropdownMenuTrigger>
                              <DropdownMenuContent align="end">
                                <DropdownMenuItem>View Details</DropdownMenuItem>
                                <DropdownMenuItem>Edit</DropdownMenuItem>
                                <DropdownMenuSeparator />
                                <DropdownMenuCheckboxItem
                                  checked={contact.tags.includes('vip')}
                                  onCheckedChange={(checked) => checked ? handleTagAdd(contact.id, 'vip') : handleTagRemove(contact.id, 'vip')}
                                >
                                  VIP
                                </DropdownMenuCheckboxItem>
                                <DropdownMenuSeparator />
                                <DropdownMenuItem
                                  onClick={() => deleteContact.mutate(contact.id)}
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
                        <TableCell colSpan={8} className="text-center py-12 text-muted-foreground">
                          No contacts found
                        </TableCell>
                      </TableRow>
                    )}
                  </TableBody>
                </Table>
              </div>

              {/* Pagination */}
              {totalPages > 1 && (
                <div className="border-t p-4 flex items-center justify-between">
                  <span className="text-sm text-muted-foreground">
                    Showing {(page - 1) * pageSize + 1} to {Math.min(page * pageSize, total)} of {total} contacts
                  </span>
                  <Pagination
                    currentPage={page}
                    totalPages={totalPages}
                    onPageChange={setPage}
                  />
                </div>
              )}
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}