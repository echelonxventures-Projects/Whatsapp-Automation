import type { Meta, StoryObj } from '@storybook/react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from './Card';
import { Button } from './Button';
import { Badge } from './Badge';

const meta = {
  title: 'UI/Card',
  component: Card,
  parameters: {
    layout: 'centered',
  },
  tags: ['autodocs'],
  argTypes: {
    className: {
      control: 'text',
      description: 'Additional CSS classes',
    },
  },
} satisfies Meta<typeof Card>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  render: () => (
    <Card className="w-[350px]">
      <CardHeader>
        <CardTitle>Card Title</CardTitle>
        <CardDescription>Card description goes here</CardDescription>
      </CardHeader>
      <CardContent>
        <p className="text-sm text-muted-foreground">
          This is the card content. You can put any content here including text, forms, tables, or other components.
        </p>
      </CardContent>
      <CardFooter className="flex justify-end gap-2">
        <Button variant="outline">Cancel</Button>
        <Button>Save</Button>
      </CardFooter>
    </Card>
  ),
};

export const Simple: Story = {
  render: () => (
    <Card className="w-[350px]">
      <CardContent className="pt-6">
        <p className="text-center text-muted-foreground">Simple card without header or footer</p>
      </CardContent>
    </Card>
  ),
};

export const WithImage: Story = {
  render: () => (
    <Card className="w-[350px] overflow-hidden">
      <div className="aspect-video bg-gradient-to-br from-primary/20 to-primary/5" />
      <CardHeader>
        <CardTitle>Card with Image</CardTitle>
        <CardDescription>Cards can have images or other media at the top</CardDescription>
      </CardHeader>
      <CardContent>
        <p className="text-sm text-muted-foreground">Content below the image</p>
      </CardContent>
    </Card>
  ),
};

export const Interactive: Story = {
  render: () => (
    <Card className="w-[350px] hover:shadow-md transition-shadow cursor-pointer">
      <CardHeader>
        <div className="flex items-center justify-between">
          <div>
            <CardTitle>Interactive Card</CardTitle>
            <CardDescription>Click to perform an action</CardDescription>
          </div>
          <Badge variant="secondary">New</Badge>
        </div>
      </CardHeader>
      <CardContent>
        <p className="text-sm text-muted-foreground">This card has hover effects and can be clicked</p>
      </CardContent>
      <CardFooter>
        <Button variant="ghost" className="w-full">View Details</Button>
      </CardFooter>
    </Card>
  ),
};

export const Grid: Story = {
  render: () => (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 max-w-4xl">
      {['Card 1', 'Card 2', 'Card 3', 'Card 4', 'Card 5', 'Card 6'].map((title, i) => (
        <Card key={i} className="h-full">
          <CardHeader>
            <CardTitle>{title}</CardTitle>
            <CardDescription>Description for {title.toLowerCase()}</CardDescription>
          </CardHeader>
          <CardContent>
            <p className="text-sm text-muted-foreground">Content for {title.toLowerCase()}</p>
          </CardContent>
          <CardFooter>
            <Button variant="outline" className="w-full">Action</Button>
          </CardFooter>
        </Card>
      ))}
    </div>
  ),
};

export const FormCard: Story = {
  render: () => (
    <Card className="w-[400px]">
      <CardHeader>
        <CardTitle>Login</CardTitle>
        <CardDescription>Enter your credentials to access your account</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="space-y-2">
          <label className="text-sm font-medium">Email</label>
          <input type="email" className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm" placeholder="you@example.com" />
        </div>
        <div className="space-y-2">
          <label className="text-sm font-medium">Password</label>
          <input type="password" className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm" placeholder="••••••••" />
        </div>
      </CardContent>
      <CardFooter className="flex flex-col gap-2">
        <Button className="w-full">Sign in</Button>
        <Button variant="ghost" className="w-full">Forgot password?</Button>
      </CardFooter>
    </Card>
  ),
};

export const StatsCard: Story = {
  render: () => (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4 max-w-4xl">
      {[
        { title: 'Total Messages', value: '12,345', change: '+12.5%', trend: 'up', color: 'bg-green-100 text-green-600' },
        { title: 'Active Users', value: '1,234', change: '+8.2%', trend: 'up', color: 'bg-blue-100 text-blue-600' },
        { title: 'Revenue', value: '$45,678', change: '-2.1%', trend: 'down', color: 'bg-red-100 text-red-600' },
        { title: 'Conversion', value: '3.2%', change: '+0.5%', trend: 'up', color: 'bg-purple-100 text-purple-600' },
      ].map((stat, i) => (
        <Card key={i}>
          <CardContent className="p-6">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm font-medium text-muted-foreground">{stat.title}</p>
                <p className="text-3xl font-bold mt-1">{stat.value}</p>
                <div className="flex items-center gap-1 mt-2">
                  <span className={cn('text-sm font-medium', stat.trend === 'up' ? 'text-green-600' : 'text-red-600')}>
                    {stat.change}
                  </span>
                  <span className="text-sm text-muted-foreground">vs last period</span>
                </div>
              </div>
              <div className={`p-3 rounded-xl ${stat.color}`}>
                <span className="w-6 h-6">📊</span>
              </div>
            </div>
          </CardContent>
        </Card>
      ))}
    </div>
  ),
};

// Need to import cn
import { cn } from '@/utils/cn';