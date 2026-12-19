import { useTabs } from '@/hooks/useSettings';
import { Tabs, TabsList, TabsTrigger, TabsContent } from '@/components/ui/Tabs';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Label } from '@/components/ui/Label';
import { PageWrapper } from '@/components/ui/PageWrapper';

export function Settings() {
  return (
    <PageWrapper title="Settings" description="Manage your account and tenant settings">
      <Tabs defaultValue="general" className="space-y-6">
        <TabsList>
          <TabsTrigger value="general">General</TabsTrigger>
          <TabsTrigger value="branding">Branding</TabsTrigger>
          <TabsTrigger value="features">Features</TabsTrigger>
          <TabsTrigger value="integrations">Integrations</TabsTrigger>
          <TabsTrigger value="retention">Retention</TabsTrigger>
        </TabsList>

        <TabsContent value="general">
          <Card>
            <CardHeader>
              <CardTitle>General Settings</CardTitle>
            </CardHeader>
            <CardContent className="space-y-6">
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <Label htmlFor="tenantName">Tenant Name</Label>
                  <Input id="tenantName" placeholder="My Company" defaultValue="My Company" />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="slug">Slug</Label>
                  <Input id="slug" placeholder="my-company" defaultValue="my-company" />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="domain">Custom Domain</Label>
                  <Input id="domain" placeholder="example.com" />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="timezone">Timezone</Label>
                  <Input id="timezone" placeholder="UTC" defaultValue="UTC" />
                </div>
              </div>
              <Button>Save Changes</Button>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="branding">
          <Card>
            <CardHeader>
              <CardTitle>Branding</CardTitle>
            </CardHeader>
            <CardContent className="space-y-6">
              <div className="space-y-2">
                <Label htmlFor="primaryColor">Primary Color</Label>
                <Input id="primaryColor" type="color" defaultValue="#25D366" className="w-20 h-10" />
              </div>
              <div className="space-y-2">
                <Label>Logo</Label>
                <Input type="file" accept="image/*" />
                <p className="text-sm text-muted-foreground">Upload a logo (PNG, SVG, max 500KB)</p>
              </div>
              <div className="space-y-2">
                <Label>Favicon</Label>
                <Input type="file" accept="image/*" />
                <p className="text-sm text-muted-foreground">Upload a favicon (ICO, PNG, max 100KB)</p>
              </div>
              <div className="space-y-2">
                <Label htmlFor="customCss">Custom CSS</Label>
                <textarea id="customCss" className="min-h-[200px] font-mono text-sm p-3 border rounded-md" placeholder="/* Custom CSS */" />
              </div>
              <Button>Save Changes</Button>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="features">
          <Card>
            <CardHeader>
              <CardTitle>Feature Flags</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              {[
                { key: 'ingestion', label: 'Ingestion', description: 'Enable data ingestion from WhatsApp' },
                { key: 'analytics', label: 'Analytics', description: 'Enable analytics and reporting' },
                { key: 'search', label: 'Search', description: 'Enable full-text search' },
                { key: 'media', label: 'Media', description: 'Enable media upload and management' },
                { key: 'webhooks', label: 'Webhooks', description: 'Enable webhook notifications' },
                { key: 'apiAccess', label: 'API Access', description: 'Enable API access for integrations' },
              ].map((feature) => (
                <div key={feature.key} className="flex items-center justify-between">
                  <div>
                    <p className="font-medium">{feature.label}</p>
                    <p className="text-sm text-muted-foreground">{feature.description}</p>
                  </div>
                  <label className="relative inline-flex items-center cursor-pointer">
                    <input type="checkbox" className="sr-only peer" defaultChecked />
                    <div className="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-4 peer-focus:ring-primary/30 dark:peer-focus:ring-primary/50 rounded-full peer dark:bg-gray-700 peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:start-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all dark:border-gray-600 peer-checked:bg-primary"></div>
                  </label>
                </div>
              ))}
              <Button>Save Changes</Button>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="integrations">
          <Card>
            <CardHeader>
              <CardTitle>WhatsApp Integration</CardTitle>
            </CardHeader>
            <CardContent className="space-y-6">
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <Label htmlFor="phoneNumberId">Phone Number ID</Label>
                  <Input id="phoneNumberId" placeholder="123456789" />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="businessAccountId">Business Account ID</Label>
                  <Input id="businessAccountId" placeholder="123456789" />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="webhookUrl">Webhook URL</Label>
                  <Input id="webhookUrl" placeholder="https://example.com/webhook" />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="verifyToken">Verify Token</Label>
                  <Input id="verifyToken" type="password" placeholder="••••••••" />
                </div>
              </div>
              <Button>Save Changes</Button>
            </CardContent>
          </Card>

          <Card className="mt-6">
            <CardHeader>
              <CardTitle>Webhook Integration</CardTitle>
            </CardHeader>
            <CardContent className="space-y-6">
              <div className="space-y-2">
                <Label htmlFor="webhookUrl2">Webhook URL</Label>
                <Input id="webhookUrl2" placeholder="https://example.com/webhook" />
              </div>
              <div className="space-y-2">
                <Label htmlFor="webhookSecret">Webhook Secret</Label>
                <Input id="webhookSecret" type="password" placeholder="••••••••" />
              </div>
              <div className="space-y-2">
                <Label>Events</Label>
                <div className="flex flex-wrap gap-2">
                  {['message.created', 'message.updated', 'contact.created', 'chat.created'].map((event) => (
                    <label key={event} className="inline-flex items-center gap-2 cursor-pointer">
                      <input type="checkbox" className="w-4 h-4 rounded border-gray-300 text-primary focus:ring-primary" defaultChecked />
                      <span className="text-sm">{event}</span>
                    </label>
                  ))}
                </div>
              </div>
              <Button>Save Changes</Button>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="retention">
          <Card>
            <CardHeader>
              <CardTitle>Data Retention</CardTitle>
            </CardHeader>
            <CardContent className="space-y-6">
              <div className="grid gap-4 sm:grid-cols-3">
                <div className="space-y-2">
                  <Label htmlFor="messagesDays">Messages (days)</Label>
                  <Input id="messagesDays" type="number" defaultValue="365" min="1" max="2555" />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="mediaDays">Media (days)</Label>
                  <Input id="mediaDays" type="number" defaultValue="90" min="1" max="2555" />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="logsDays">Logs (days)</Label>
                  <Input id="logsDays" type="number" defaultValue="30" min="1" max="2555" />
                </div>
              </div>
              <Button>Save Changes</Button>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </PageWrapper>
  );
}