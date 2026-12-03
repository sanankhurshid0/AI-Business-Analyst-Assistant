import { TriangleAlert } from 'lucide-react'
import { Button } from '@/components/ui/button'
import type { ApiError } from '@/services/api'

interface ErrorMessageProps {
  error: ApiError
  onRetry?: () => void
}

/** A user-facing error with the backend's own message and an optional retry. */
export function ErrorMessage({ error, onRetry }: ErrorMessageProps) {
  return (
    <div
      role="alert"
      className="flex flex-col gap-2 rounded-lg border border-destructive/40 bg-destructive/10 p-4 text-sm"
    >
      <div className="flex items-start gap-2 font-medium text-destructive">
        <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
        <span>{error.message}</span>
      </div>
      {error.requestId && (
        <span className="text-xs text-muted-foreground">Request ID: {error.requestId}</span>
      )}
      {onRetry && (
        <Button variant="outline" size="sm" className="self-start" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  )
}
