import { PageWrapper } from '@/components/ui/PageWrapper';
import { Card, CardContent } from '@/components/ui/Card';
import { LoadingSpinner } from '@/components/ui/LoadingSpinner';

export function MessageDetail() {
  return (
    <PageWrapper title="Message" description="View message details">
      <Card>
        <CardContent className="p-0">
          <div className="flex items-center justify-center h-96">
            <LoadingSpinner size="lg" />
          </div>
        </CardContent>
      </Card>
    </PageWrapper>
  );
}