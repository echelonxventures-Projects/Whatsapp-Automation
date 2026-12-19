import { useParams } from 'react-router-dom';
import { useContact } from '@/hooks/useContacts';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { LoadingSpinner } from '@/components/ui/LoadingSpinner';
import { PageWrapper } from '@/components/ui/PageWrapper';
import { formatPhoneNumber, formatDateTime, cn, getStatusColor } from '@/utils';
import { Mail, MapPin, Calendar, Building2, Tag, MessageSquare, Phone, Loader2 } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { Tabs, TabsList, TabsTrigger, TabsContent } from '@/components/ui/Tabs';

export function ContactDetail() {
  const { id } = useParams();
  const { data: contact, isLoading } = useContact(id);

  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-64">
        <LoadingSpinner size="lg" />
      </div>
    );
  }

  if (!contact) {
    return (
      <PageWrapper title="Contact Not Found" description="The contact you're looking for doesn't exist.">
        <Button onClick={() => window.history.back()}>Go Back</Button>
      </PageWrapper>
    );
  }

  return (
    <PageWrapper
      title={contact.name || 'Unnamed Contact'}
      description={formatPhoneNumber(contact.phoneNumber)}
      action={
        <Button variant="outline">
          <MessageSquare className="w-4 h-4 mr-2" />
          Send Message
        </Button>
      }
    >
      <div className="grid gap-6 lg:grid-cols-3">
        {/* Profile Card */}
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Profile</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex items-center gap-4">
              <div className="w-16 h-16 rounded-full bg-primary flex items-center justify-center text-primary-foreground text-2xl font-bold">
                {contact.name?.charAt(0).toUpperCase() || contact.phoneNumber.charAt(0)}
              </div>
              <div>
                <p className="font-medium">{contact.name || 'Unnamed'}</p>
                <p className="text-sm text-muted-foreground">{formatPhoneNumber(contact.phoneNumber)}</p>
              </div>
            </div>

            <div className="flex items-center gap-2 text-sm">
              <span className={cn('px-2 py-1 rounded-full text-xs font-medium', getStatusColor(contact.status))}>
                {contact.status.replace('_', ' ')}
              </span>
              <Badge variant="secondary">{contact.source}</Badge>
            </div>

            {contact.email && (
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                <Mail className="w-4 h-4" />
                <span>{contact.email}</span>
              </div>
            )}

            {contact.profile?.company && (
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                <Building2 className="w-4 h-4" />
                <span>{contact.profile.company}</span>
              </div>
            )}

            {contact.profile?.title && (
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                <Badge variant="outline">{contact.profile.title}</Badge>
              </div>
            )}

            {contact.profile?.city && (
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                <MapPin className="w-4 h-4" />
                <span>{contact.profile.city}{contact.profile.country && `, ${contact.profile.country}`}</span>
              </div>
            )}

            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <Calendar className="w-4 h-4" />
              <span>Added {formatDateTime(contact.createdAt)}</span>
            </div>

            <div className="pt-4 border-t">
              <h4 className="font-medium mb-2">Tags</h4>
              <div className="flex flex-wrap gap-1">
                {contact.tags.length > 0 ? (
                  contact.tags.map((tag) => (
                    <Badge key={tag} variant="secondary">{tag}</Badge>
                  ))
                ) : (
                  <span className="text-sm text-muted-foreground">No tags</span>
                )}
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Details & Activity */}
        <div className="lg:col-span-2 space-y-6">
          <Tabs defaultValue="overview">
            <TabsList>
              <TabsTrigger value="overview">Overview</TabsTrigger>
              <TabsTrigger value="chats">Chats ({contact._count?.chats || 0})</TabsTrigger>
              <TabsTrigger value="messages">Messages ({contact._count?.messages || 0})</TabsTrigger>
              <TabsTrigger value="activity">Activity</TabsTrigger>
            </TabsList>

            <TabsContent value="overview" className="space-y-4">
              <Card>
                <CardHeader>
                  <CardTitle>Contact Information</CardTitle>
                </CardHeader>
                <CardContent className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label className="text-sm text-muted-foreground">Phone Number</label>
                    <p className="font-medium">{formatPhoneNumber(contact.phoneNumber)}</p>
                  </div>
                  <div>
                    <label className="text-sm text-muted-foreground">WhatsApp ID</label>
                    <p className="font-medium font-mono text-sm">{contact.id}</p>
                  </div>
                  {contact.profile?.firstName && (
                    <div>
                      <label className="text-sm text-muted-foreground">First Name</label>
                      <p className="font-medium">{contact.profile.firstName}</p>
                    </div>
                  )}
                  {contact.profile?.lastName && (
                    <div>
                      <label className="text-sm text-muted-foreground">Last Name</label>
                      <p className="font-medium">{contact.profile.lastName}</p>
                    </div>
                  )}
                  {contact.profile?.email && (
                    <div className="sm:col-span-2">
                      <label className="text-sm text-muted-foreground">Email</label>
                      <p className="font-medium">{contact.profile.email}</p>
                    </div>
                  )}
                  {contact.profile?.address && (
                    <div className="sm:col-span-2">
                      <label className="text-sm text-muted-foreground">Address</label>
                      <p className="font-medium">{contact.profile.address}</p>
                    </div>
                  )}
                  {contact.profile?.city && (
                    <div>
                      <label className="text-sm text-muted-foreground">City</label>
                      <p className="font-medium">{contact.profile.city}</p>
                    </div>
                  )}
                  {contact.profile?.country && (
                    <div>
                      <label className="text-sm text-muted-foreground">Country</label>
                      <p className="font-medium">{contact.profile.country}</p>
                    </div>
                  )}
                  {contact.profile?.timezone && (
                    <div>
                      <label className="text-sm text-muted-foreground">Timezone</label>
                      <p className="font-medium">{contact.profile.timezone}</p>
                    </div>
                  )}
                  {contact.profile?.locale && (
                    <div>
                      <label className="text-sm text-muted-foreground">Locale</label>
                      <p className="font-medium">{contact.profile.locale}</p>
                    </div>
                  )}
                  {contact.profile?.birthday && (
                    <div>
                      <label className="text-sm text-muted-foreground">Birthday</label>
                      <p className="font-medium">{contact.profile.birthday}</p>
                    </div>
                  )}
                  {contact.profile?.notes && (
                    <div className="sm:col-span-2">
                      <label className="text-sm text-muted-foreground">Notes</label>
                      <p className="font-medium whitespace-pre-wrap">{contact.profile.notes}</p>
                    </div>
                  )}
                </CardContent>
              </Card>

              {/* Custom Fields */}
              {Object.keys(contact.customFields || {}).length > 0 && (
                <Card>
                  <CardHeader>
                    <CardTitle>Custom Fields</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <dl className="grid gap-4 sm:grid-cols-2">
                      {Object.entries(contact.customFields).map(([key, value]) => (
                        <div key={key}>
                          <dt className="text-sm text-muted-foreground">{key}</dt>
                          <dd className="font-medium">{String(value)}</dd>
                        </div>
                      ))}
                    </dl>
                  </CardContent>
                </Card>
              )}
            </TabsContent>

            <TabsContent value="chats">
              <Card>
                <CardContent className="p-0">
                  <div className="text-center py-12 text-muted-foreground">
                    <MessageSquare className="w-12 h-12 mx-auto mb-4 opacity-50" />
                    <p>Chat history will be displayed here</p>
                  </div>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value="messages">
              <Card>
                <CardContent className="p-0">
                  <div className="text-center py-12 text-muted-foreground">
                    <Loader2 className="w-12 h-12 mx-auto mb-4 opacity-50" />
                    <p>Message history will be displayed here</p>
                  </div>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value="activity">
              <Card>
                <CardContent className="p-0">
                  <div className="text-center py-12 text-muted-foreground">
                    <Loader2 className="w-12 h-12 mx-auto mb-4 opacity-50" />
                    <p>Activity timeline will be displayed here</p>
                  </div>
                </CardContent>
              </Card>
            </TabsContent>
          </Tabs>
        </div>
      </div>
    </PageWrapper>
  );
}