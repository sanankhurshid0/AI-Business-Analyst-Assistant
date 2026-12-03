import { BookmarkPlus, Info } from 'lucide-react'
import { useState } from 'react'
import { AnalysisResultView } from '@/components/analysis/AnalysisResultView'
import { MarkdownContent } from '@/components/chat/MarkdownContent'
import { SqlPreview } from '@/components/chat/SqlPreview'
import { AddToDashboardDialog } from '@/components/dashboard/AddToDashboardDialog'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import type { ChatMessage } from '@/store/chatStore'

/** One message in the conversation. */
export function ChatMessageItem({ message }: { message: ChatMessage }) {
  const { role, content, sql, analysis } = message
  const [dialogOpen, setDialogOpen] = useState(false)
  // A message is worth saving as a dashboard widget only when it carries a
  // deterministic analysis - an "unsupported" result has nothing a saved
  // widget could usefully re-run.
  const canAddToDashboard = Boolean(analysis) && analysis?.analysis.kind !== 'unsupported'

  if (role === 'user') {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-primary px-4 py-2 text-sm whitespace-pre-wrap text-primary-foreground">
          {content}
        </div>
      </div>
    )
  }

  return (
    <div className="flex justify-start">
      <div
        className={cn(
          'max-w-[85%] rounded-2xl rounded-bl-sm border px-4 py-3',
          role === 'system' ? 'border-dashed bg-muted/60 text-muted-foreground' : 'bg-card',
        )}
      >
        {role === 'system' && <Info className="mb-1 size-4" aria-label="Notice" role="img" />}
        {analysis ? (
          <AnalysisResultView analysis={analysis} />
        ) : (
          <MarkdownContent content={content} />
        )}
        {sql && <SqlPreview sql={sql} />}
        {canAddToDashboard && (
          <div className="mt-2">
            <Button variant="outline" size="sm" onClick={() => setDialogOpen(true)}>
              <BookmarkPlus aria-hidden />
              Add to dashboard
            </Button>
          </div>
        )}
      </div>
      {dialogOpen && canAddToDashboard && analysis && (
        <AddToDashboardDialog
          onClose={() => setDialogOpen(false)}
          question={analysis.question}
          defaultTitle={analysis.question}
        />
      )}
    </div>
  )
}
