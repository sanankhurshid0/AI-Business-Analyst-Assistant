import { Check, ChevronDown, ChevronRight, Copy } from 'lucide-react'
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
      return // Clipboard access can be refused (for example on insecure origins).
    }
    setCopied(true)
    window.setTimeout(() => setCopied(false), 1500)
  }

  return (
    <div className="mt-3 rounded-md border bg-card">
      <div className="flex items-center justify-between px-2 py-1">
        <Button
          variant="ghost"
          size="sm"
          aria-expanded={open}
          onClick={() => setOpen((value) => !value)}
        >
          {open ? <ChevronDown aria-hidden /> : <ChevronRight aria-hidden />}
          {open ? 'Hide SQL' : 'Show SQL'}
        </Button>
        {open && (
          <Button variant="ghost" size="sm" onClick={() => void copy()}>
            {copied ? <Check aria-hidden /> : <Copy aria-hidden />}
            {copied ? 'Copied' : 'Copy'}
          </Button>
        )}
      </div>
      {open && (
        <pre className="overflow-x-auto border-t p-3 text-sm">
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
