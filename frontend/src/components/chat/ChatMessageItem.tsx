

import { BookmarkPlus, Info, Sparkles } from 'lucide-react'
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

  // Only deterministic analysis results can be saved as dashboard widgets.
  const canAddToDashboard = Boolean(analysis) && analysis?.analysis.kind !== 'unsupported'

  if (role === 'user') {
    return (
      <div className="flex justify-end py-2">
        <div className="max-w-[85%] rounded-2xl rounded-br-md border border-[#A5ED48] bg-[#B7FF59] px-5 py-3 text-sm leading-7 text-[#191C19] shadow-sm whitespace-pre-wrap">
          {content}
        </div>
      </div>
    )
  }

  return (
    <div className="flex items-start justify-start gap-3 py-3">
      {role === 'assistant' && (
        <div className="mt-1 flex size-9 shrink-0 items-center justify-center rounded-xl bg-[#EAF8D9] text-[#527D20]">
          <Sparkles className="size-4" aria-hidden="true" />
        </div>
      )}

      {role === 'system' && (
        <div className="mt-1 flex size-9 shrink-0 items-center justify-center rounded-xl bg-muted text-muted-foreground">
          <Info className="size-4" aria-label="Notice" role="img" />
        </div>
      )}

      <div
        className={cn(
          'min-w-0 w-full max-w-[min(100%,1100px)] rounded-2xl border px-5 py-4 shadow-sm',
          role === 'system'
            ? 'border-dashed border-border bg-muted/50 text-muted-foreground'
            : 'border-border/80 bg-white text-foreground',
        )}
      >
        {analysis ? (
          <AnalysisResultView analysis={analysis} />
        ) : (
          <MarkdownContent content={content} />
        )}

        {sql && (
          <div className="mt-4 border-t border-border/70 pt-3">
            <SqlPreview sql={sql} />
          </div>
        )}

        {canAddToDashboard && (
          <div className="mt-4 border-t border-border/70 pt-3">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setDialogOpen(true)}
              className="rounded-lg border-[#D8E8C5] text-[#527D20] hover:bg-[#F1F9E9]"
            >
              <BookmarkPlus aria-hidden="true" />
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
