
import { Check, ChevronDown, ChevronRight, Copy, Code2 } from 'lucide-react'
import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { highlightSql } from '@/lib/highlight'

/** A collapsible, syntax-highlighted view of the SQL behind an answer. */
export function SqlPreview({ sql }: { sql: string }) {
  const [open, setOpen] = useState(false)
  const [copied, setCopied] = useState(false)

  async function copy(): Promise<void> {
    try {
      await navigator.clipboard.writeText(sql)
    } catch {
      return
    }

    setCopied(true)
    window.setTimeout(() => setCopied(false), 1500)
  }

  return (
    <div className="mt-4 overflow-hidden rounded-xl border border-[#303630] bg-[#191C19] shadow-sm">
      <div className="flex items-center justify-between gap-3 border-b border-white/10 px-3 py-2">
        <Button
          variant="ghost"
          size="sm"
          aria-expanded={open}
          onClick={() => setOpen((value) => !value)}
          className="h-8 rounded-lg px-2 text-xs font-medium text-white/75 hover:bg-white/10 hover:text-white"
        >
          {open ? (
            <ChevronDown className="size-4" aria-hidden="true" />
          ) : (
            <ChevronRight className="size-4" aria-hidden="true" />
          )}
          <Code2 className="size-4 text-[#B7FF59]" aria-hidden="true" />
          {open ? 'Hide SQL' : 'Show SQL'}
        </Button>

        {open && (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => void copy()}
            className="h-8 rounded-lg px-2 text-xs text-white/70 hover:bg-white/10 hover:text-white"
          >
            {copied ? (
              <Check className="size-4 text-[#B7FF59]" aria-hidden="true" />
            ) : (
              <Copy className="size-4" aria-hidden="true" />
            )}
            {copied ? 'Copied' : 'Copy'}
          </Button>
        )}
      </div>

      {open && (
        <pre className="max-h-[420px] overflow-auto p-4 text-[13px] leading-7 text-[#E5EAE1]">
          <code
            className="hljs font-mono"
            aria-label="SQL query"
            dangerouslySetInnerHTML={{ __html: highlightSql(sql) }}
          />
        </pre>
      )}
    </div>
  )
}
