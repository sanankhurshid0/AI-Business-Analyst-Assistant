import { ChartView } from '@/charts/ChartView'
import { MarkdownContent } from '@/components/chat/MarkdownContent'
import { ResultsTable } from '@/components/chat/ResultsTable'
import { summarizeAnalysis } from '@/lib/analysisSummary'
import type { AnalysisResponse } from '@/types/api'

/**
 * Renders one `AnalysisResponse` in full: its Markdown summary (answer,
 * including any "Notes" section for limitations or an unsupported-analysis
 * message - see `lib/analysisSummary.ts`), its chart when there is one, and
 * its primary query's results table when there is one.
 *
 * This is the one place that turns an `AnalysisResponse` into its rendered
 * form. It takes the full response, not a pre-built summary string, so it
 * can be driven directly by anything holding an `AnalysisResponse` -
 * `ChatMessageItem` (Phase 9/10) and dashboard widgets (Phase 11F) alike -
 * without each caller recomputing the summary or re-deciding whether a
 * chart/table belongs on screen.
 *
 * Nothing here fabricates a chart or table row: a response with no chart
 * renders no chart, and a response with no primary query result (no
 * `queries[0]`) renders no table at all - `ResultsTable` itself handles a
 * primary result with zero rows by saying so, rather than an empty table.
 */
export function AnalysisResultView({ analysis }: { analysis: AnalysisResponse }) {
  const primaryResult = analysis.queries[0]?.result

  return (
    <>
      <MarkdownContent content={summarizeAnalysis(analysis)} />
      {analysis.chart && (
        <div className="mt-3">
          <ChartView chart={analysis.chart} />
        </div>
      )}
      {primaryResult && <ResultsTable result={primaryResult} />}
    </>
  )
}
