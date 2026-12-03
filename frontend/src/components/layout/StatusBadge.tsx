import { Badge } from '@/components/ui/badge'
import { useHealth, type BackendStatus } from '@/hooks/useHealth'

const LABELS: Record<
  BackendStatus,
  { text: string; variant: 'secondary' | 'success' | 'warning' | 'destructive' }
> = {
  checking: { text: 'Checking backend…', variant: 'secondary' },
  online: { text: 'Backend online', variant: 'success' },
  degraded: { text: 'Database unavailable', variant: 'warning' },
  offline: { text: 'Backend offline', variant: 'destructive' },
}

export function StatusBadge() {
  const { status, health } = useHealth()
  const { text, variant } = LABELS[status]
  return (
    <div className="flex flex-col gap-1">
      <Badge variant={variant} role="status">
        {text}
      </Badge>
      {health && (
        <>
          <span className="text-xs text-muted-foreground">
            v{health.version} · {health.environment}
          </span>
          <span className="text-xs text-muted-foreground">
            AI: {health.llm_provider} · {health.llm === 'configured' ? 'ready' : 'not configured'}
          </span>
        </>
      )}
    </div>
  )
}
