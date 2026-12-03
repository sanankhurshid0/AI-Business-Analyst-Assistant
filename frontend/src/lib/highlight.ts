import hljs from 'highlight.js/lib/core'
import sql from 'highlight.js/lib/languages/sql'

hljs.registerLanguage('sql', sql)

/** Highlight SQL. The returned HTML is escaped by highlight.js, so it is safe to inject. */
export function highlightSql(code: string): string {
  return hljs.highlight(code, { language: 'sql' }).value
}
