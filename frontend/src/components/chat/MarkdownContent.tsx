import Markdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { highlightSql } from '@/lib/highlight'
import { cn } from '@/lib/utils'

const components: Components = {
  code({ className, children, ...props }) {
    const language = /language-(\w+)/.exec(className ?? '')?.[1]
    if (language === 'sql') {
      const code = String(children).replace(/\n$/, '')
      return (
        <code className="hljs font-mono" dangerouslySetInnerHTML={{ __html: highlightSql(code) }} />
      )
    }
    return (
      <code
        className={cn('rounded bg-muted px-1 py-0.5 font-mono text-[0.85em]', className)}
        {...props}
      >
        {children}
      </code>
    )
  },
  pre: ({ children }) => (
    <pre className="my-2 overflow-x-auto rounded-md bg-muted p-3 text-sm">{children}</pre>
  ),
  a: ({ children, href }) => (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="font-medium text-primary underline-offset-4 hover:underline"
    >
      {children}
    </a>
  ),
  p: ({ children }) => <p className="my-2 first:mt-0 last:mb-0">{children}</p>,
  ul: ({ children }) => <ul className="my-2 list-disc pl-5">{children}</ul>,
  ol: ({ children }) => <ol className="my-2 list-decimal pl-5">{children}</ol>,
  table: ({ children }) => (
    <div className="my-2 overflow-x-auto">
      <table className="w-full border-collapse text-sm">{children}</table>
    </div>
  ),
  th: ({ children }) => <th className="border-b px-2 py-1 text-left font-medium">{children}</th>,
  td: ({ children }) => <td className="border-b px-2 py-1">{children}</td>,
}

/** Render assistant text as Markdown (GitHub flavour). Raw HTML in the text is not rendered. */
export function MarkdownContent({ content }: { content: string }) {
  return (
    <div className="text-sm leading-relaxed break-words">
      <Markdown remarkPlugins={[remarkGfm]} components={components}>
        {content}
      </Markdown>
    </div>
  )
}
