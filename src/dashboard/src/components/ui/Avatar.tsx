import { forwardRef, HTMLAttributes, useId } from 'react';
import { cn } from '@/utils/cn';

interface AvatarProps extends HTMLAttributes<HTMLDivElement> {}

export const Avatar = forwardRef<HTMLDivElement, AvatarProps>(
  ({ className, children, ...props }, ref) => {
    const id = useId();
    const imageId = `${id}-image`;
    const fallbackId = `${id}-fallback`;

    return (
      <div
        ref={ref}
        className={cn('relative flex h-10 w-10 shrink-0 overflow-hidden rounded-full', className)}
        {...props}
      >
        {React.Children.map(children, (child) => {
          if (!child) return null;
          if (child.type === AvatarImage) {
            return React.cloneElement(child as React.ReactElement, { id: imageId, fallbackId });
          }
          if (child.type === AvatarFallback) {
            return React.cloneElement(child as React.ReactElement, { id: fallbackId, imageId });
          }
          return child;
        })}
      </div>
    );
  }
);

Avatar.displayName = 'Avatar';

interface AvatarImageProps extends HTMLAttributes<HTMLImageElement> {
  id?: string;
  fallbackId?: string;
}

export const AvatarImage = forwardRef<HTMLImageElement, AvatarImageProps>(
  ({ className, id, fallbackId, onError, ...props }, ref) => (
    <img
      ref={ref}
      id={id}
      className={cn('aspect-square h-full w-full object-cover', className)}
      onError={(e) => {
        e.currentTarget.style.display = 'none';
        const fallback = document.getElementById(fallbackId);
        if (fallback) fallback.style.display = 'flex';
        onError?.(e);
      }}
      {...props}
    />
  )
);

AvatarImage.displayName = 'AvatarImage';

interface AvatarFallbackProps extends HTMLAttributes<HTMLSpanElement> {
  id?: string;
  imageId?: string;
  delay?: number;
}

export const AvatarFallback = forwardRef<HTMLSpanElement, AvatarFallbackProps>(
  ({ className, id, imageId, delay = 0, children, ...props }, ref) => (
    <span
      ref={ref}
      id={id}
      className={cn(
        'flex h-full w-full items-center justify-center rounded-full bg-muted',
        'text-sm font-medium text-muted-foreground',
        className
      )}
      style={{ display: delay > 0 ? 'none' : 'flex' }}
      {...props}
    >
      {children}
    </span>
  )
);

AvatarFallback.displayName = 'AvatarFallback';