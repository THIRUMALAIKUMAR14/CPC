import clsx from 'clsx'
import { ArrowRight, CheckCircle2, ChevronRight, Eye, RefreshCw, TrendingUp } from 'lucide-react'
import { formatValue } from '../../lib/format.js'

export default function RescanComparison({ previousReport, currentReport, activeView, onViewSwitch }) {
  if (!previousReport || !currentReport) return null

  const prevScore = previousReport.summary?.compliance_score ?? null
  const newScore = currentReport.summary?.compliance_score ?? null

  const prevCounts = previousReport.summary?.counts ?? {}
  const newCounts = currentReport.summary?.counts ?? {}

  const hasScoreDiff = prevScore !== null && newScore !== null
  const scoreDiff = hasScoreDiff ? (newScore - prevScore).toFixed(1) : null
  const isPositive = scoreDiff !== null && Number(scoreDiff) > 0

  // Headline wording (per requirement: do not claim legally compliant, use screening result improved / more declarations detected)
  const headline = isPositive
    ? 'Screening result improved'
    : (newCounts.DETECTED || 0) > (prevCounts.DETECTED || 0)
      ? 'More declarations were successfully detected'
      : 'Rescan Comparison'

  // Identify changed results between previous and new scans
  const changedResults = []
  const prevMap = new Map((previousReport.results || []).map((r) => [r.rule_id, r]))

  for (const newR of currentReport.results || []) {
    const prevR = prevMap.get(newR.rule_id)
    if (!prevR) continue

    const prevVal = prevR.detected_value ?? prevR.found_value
    const newVal = newR.detected_value ?? newR.found_value

    const statusChanged = prevR.status !== newR.status
    const valChanged = String(prevVal ?? '').trim() !== String(newVal ?? '').trim()

    if (statusChanged || (valChanged && newVal)) {
      changedResults.push({
        title: newR.title,
        field: newR.field,
        ruleNo: newR.sub_rule || newR.rule_no,
        prevStatus: prevR.status,
        newStatus: newR.status,
        prevVal: prevVal ? formatValue(prevVal) : prevR.status === 'OCR_UNCERTAIN' ? 'OCR uncertain' : 'Not detected',
        newVal: newVal ? formatValue(newVal) : newR.status === 'OCR_UNCERTAIN' ? 'OCR uncertain' : 'Not detected',
        improved: newR.status === 'DETECTED' && prevR.status !== 'DETECTED',
      })
    }
  }

  return (
    <section
      aria-label="Rescan Comparison"
      className="rounded-2xl border border-indigo-500/30 bg-slate-900 p-5 shadow-soft ring-1 ring-indigo-500/20 text-slate-100"
    >
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-500/10 text-indigo-400 ring-1 ring-indigo-500/20">
            <RefreshCw className="h-5 w-5" aria-hidden />
          </div>
          <div>
            <h2 className="text-base font-semibold tracking-tight text-white flex items-center gap-2">
              Rescan Comparison
              <span className="rounded-full bg-indigo-500/10 px-2.5 py-0.5 text-xs font-medium text-indigo-300 ring-1 ring-indigo-500/20">
                {headline}
              </span>
            </h2>
            <p className="text-xs text-slate-400">
              Comparing previous scan with latest re-analyzed packet image
            </p>
          </div>
        </div>

        {/* Scan view toggle buttons */}
        <div className="flex items-center gap-1.5 rounded-xl bg-slate-800/80 p-1 ring-1 ring-slate-700/60 text-xs">
          <button
            type="button"
            onClick={() => onViewSwitch('previous')}
            className={clsx(
              'flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-medium transition',
              activeView === 'previous'
                ? 'bg-slate-700 text-white shadow-sm'
                : 'text-slate-400 hover:text-slate-200',
            )}
          >
            <Eye className="h-3.5 w-3.5" aria-hidden />
            View Previous Scan
          </button>
          <button
            type="button"
            onClick={() => onViewSwitch('new')}
            className={clsx(
              'flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-medium transition',
              activeView === 'new'
                ? 'bg-indigo-600 text-white shadow-sm'
                : 'text-slate-400 hover:text-slate-200',
            )}
          >
            <Eye className="h-3.5 w-3.5" aria-hidden />
            View New Scan
          </button>
        </div>
      </div>

      {/* Scores comparison banner */}
      <div className="mt-4 grid gap-4 sm:grid-cols-3 rounded-xl bg-slate-800/50 p-4 ring-1 ring-slate-800 text-center">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Previous Score
          </span>
          <p className="mt-1 text-2xl font-bold tracking-tight text-slate-300 tabular-nums">
            {prevScore !== null ? `${prevScore} / 100` : 'N/A'}
          </p>
        </div>

        <div className="flex flex-col items-center justify-center border-y sm:border-y-0 sm:border-x border-slate-700/60 py-2 sm:py-0">
          {scoreDiff !== null ? (
            <div className={clsx('inline-flex items-center gap-1 text-base font-bold tabular-nums', isPositive ? 'text-emerald-400' : 'text-slate-300')}>
              <TrendingUp className="h-4 w-4" aria-hidden />
              {isPositive ? `+${scoreDiff}` : scoreDiff} points
            </div>
          ) : (
            <span className="text-xs text-slate-400">Scores evaluated</span>
          )}
          <span className="text-[11px] text-slate-400">preliminary screening delta</span>
        </div>

        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            New Score
          </span>
          <p className="mt-1 text-2xl font-bold tracking-tight text-white tabular-nums">
            {newScore !== null ? `${newScore} / 100` : 'N/A'}
          </p>
        </div>
      </div>

      {/* Counts Comparison Breakdown */}
      <div className="mt-4 grid gap-3 sm:grid-cols-3 text-xs">
        <div className="rounded-xl bg-slate-800/40 p-3 ring-1 ring-slate-800">
          <div className="font-semibold text-slate-300">OCR Uncertain</div>
          <div className="mt-1.5 flex items-center justify-between text-slate-400">
            <span>Previous: <strong className="text-slate-200">{prevCounts.OCR_UNCERTAIN || 0}</strong></span>
            <ArrowRight className="h-3 w-3 text-slate-500" />
            <span>New: <strong className="text-white">{newCounts.OCR_UNCERTAIN || 0}</strong></span>
          </div>
        </div>

        <div className="rounded-xl bg-slate-800/40 p-3 ring-1 ring-slate-800">
          <div className="font-semibold text-slate-300">Missing</div>
          <div className="mt-1.5 flex items-center justify-between text-slate-400">
            <span>Previous: <strong className="text-slate-200">{prevCounts.MISSING || 0}</strong></span>
            <ArrowRight className="h-3 w-3 text-slate-500" />
            <span>New: <strong className="text-white">{newCounts.MISSING || 0}</strong></span>
          </div>
        </div>

        <div className="rounded-xl bg-slate-800/40 p-3 ring-1 ring-slate-800">
          <div className="font-semibold text-slate-300">Detected</div>
          <div className="mt-1.5 flex items-center justify-between text-slate-400">
            <span>Previous: <strong className="text-slate-200">{prevCounts.DETECTED || 0}</strong></span>
            <ArrowRight className="h-3 w-3 text-slate-500" />
            <span>New: <strong className="text-white">{newCounts.DETECTED || 0}</strong></span>
          </div>
        </div>
      </div>

      {/* Changed Results List */}
      {changedResults.length > 0 && (
        <div className="mt-4 rounded-xl border border-slate-800 bg-slate-800/30 p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-3">
            Changed Results ({changedResults.length})
          </h3>
          <ul className="divide-y divide-slate-800 space-y-2">
            {changedResults.map((item, i) => (
              <li key={i} className="pt-2 first:pt-0 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs">
                <div className="flex items-center gap-2">
                  <CheckCircle2
                    className={clsx(
                      'h-4 w-4 shrink-0',
                      item.improved ? 'text-emerald-400' : 'text-slate-400',
                    )}
                    aria-hidden
                  />
                  <div>
                    <span className="font-medium text-slate-200">{item.title}</span>
                    <span className="ml-2 font-mono text-[11px] text-slate-500">
                      {item.ruleNo}
                    </span>
                  </div>
                </div>
                <div className="flex items-center gap-3 font-mono text-[11px] pl-6 sm:pl-0">
                  <span className="text-slate-400">Prev: <span className="text-slate-300">{item.prevVal}</span></span>
                  <ChevronRight className="h-3 w-3 text-slate-500" />
                  <span className={clsx('font-semibold', item.improved ? 'text-emerald-400' : 'text-white')}>
                    New: {item.newVal}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
