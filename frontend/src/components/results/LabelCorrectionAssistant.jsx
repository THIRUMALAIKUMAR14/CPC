import { useState } from 'react'
import {
  Wrench,
  CheckCircle2,
  AlertTriangle,
  HelpCircle,
  Eye,
  BookOpen,
  RefreshCw,
  Check,
  ChevronDown,
  ChevronUp,
  FileCheck,
  ShieldAlert,
} from 'lucide-react'
import * as api from '../../api.js'
import { useToast } from '../common/toastContext.js'

export default function LabelCorrectionAssistant({ report, onShowRule, onRescan }) {
  const toast = useToast()
  const [filter, setFilter] = useState('ALL') // ALL | ACTION_NEEDED | RESOLVED
  const [expandedId, setExpandedId] = useState(null)
  const [reviewedIds, setReviewedIds] = useState(() => new Set(report?.reviewed_rule_ids || []))
  const [savingNotes, setSavingNotes] = useState(false)

  if (!report) return null

  const guidanceList = report.correction_guidance || []
  const results = report.results || []

  // Combine guidance with matching rule results
  const items = guidanceList.map((g) => {
    const matchRule = results.find((r) => r.rule_id === g.rule_id)
    return {
      ...g,
      ruleResult: matchRule,
      severity: matchRule?.severity || 'mandatory',
    }
  })

  const actionItems = items.filter((it) => it.status !== 'DETECTED' && it.status !== 'NOT_APPLICABLE')
  const resolvedCount = items.filter((it) => reviewedIds.has(it.rule_id) || it.status === 'DETECTED').length
  const progressPercent = items.length > 0 ? Math.round((resolvedCount / items.length) * 100) : 100

  const toggleReviewed = async (ruleId) => {
    const next = new Set(reviewedIds)
    if (next.has(ruleId)) {
      next.delete(ruleId)
    } else {
      next.add(ruleId)
    }
    setReviewedIds(next)

    try {
      setSavingNotes(true)
      await api.updateScanNotes(report.analysis_id, {
        reviewed_rule_ids: Array.from(next),
      })
      toast.success('Checklist updated', 'Review status recorded for this scan.')
    } catch (err) {
      toast.error('Failed to update review status', api.errorMessage(err))
    } finally {
      setSavingNotes(false)
    }
  }

  const filteredItems = items.filter((it) => {
    const isReviewed = reviewedIds.has(it.rule_id)
    if (filter === 'ACTION_NEEDED') return !isReviewed && it.status !== 'DETECTED' && it.status !== 'NOT_APPLICABLE'
    if (filter === 'RESOLVED') return isReviewed || it.status === 'DETECTED'
    return true
  })

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      {/* Header & Checklist Overview */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between border-b border-slate-100 pb-4 dark:border-slate-800">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-950/60 dark:text-indigo-400">
            <Wrench className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100 flex items-center gap-2">
              Label Correction Assistant
              <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-400">
                Rule-Grounded Guidance
              </span>
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Deterministic compliance actions & label correction checklist under LM (Packaged Commodities) Rules, 2011
            </p>
          </div>
        </div>

        {/* Progress & Counter */}
        <div className="flex items-center gap-3 bg-slate-50 rounded-xl p-2.5 dark:bg-slate-950/60 ring-1 ring-slate-200/60 dark:ring-slate-800">
          <div className="flex flex-col text-right">
            <span className="text-xs font-semibold text-slate-900 dark:text-slate-100">
              {resolvedCount} / {items.length} Checked
            </span>
            <span className="text-[11px] text-slate-500">
              {actionItems.length} require action
            </span>
          </div>
          <div className="h-8 w-8 rounded-full border-2 border-indigo-600/30 flex items-center justify-center text-xs font-bold text-indigo-600 dark:text-indigo-400">
            {progressPercent}%
          </div>
        </div>
      </div>

      {/* Filter Tabs */}
      <div className="mt-4 flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => setFilter('ALL')}
          className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
            filter === 'ALL'
              ? 'bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900'
              : 'bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-400'
          }`}
        >
          All Requirements ({items.length})
        </button>
        <button
          type="button"
          onClick={() => setFilter('ACTION_NEEDED')}
          className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
            filter === 'ACTION_NEEDED'
              ? 'bg-amber-600 text-white'
              : 'bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-400'
          }`}
        >
          Action Needed ({actionItems.length})
        </button>
        <button
          type="button"
          onClick={() => setFilter('RESOLVED')}
          className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
            filter === 'RESOLVED'
              ? 'bg-emerald-600 text-white'
              : 'bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-400'
          }`}
        >
          Resolved / Compliant ({resolvedCount})
        </button>
      </div>

      {/* Checklist Accordion */}
      <div className="mt-4 space-y-3">
        {filteredItems.length === 0 ? (
          <div className="py-8 text-center text-xs text-slate-500">
            No items matching selected filter.
          </div>
        ) : (
          filteredItems.map((item) => {
            const isExpanded = expandedId === item.rule_id
            const isReviewed = reviewedIds.has(item.rule_id)
            const isMissing = item.status === 'MISSING'
            const isUncertain = item.status === 'OCR_UNCERTAIN'
            const isReviewReq = item.status === 'REVIEW_REQUIRED'
            const isDetected = item.status === 'DETECTED'

            return (
              <div
                key={item.rule_id}
                className={`overflow-hidden rounded-xl border transition ${
                  isReviewed
                    ? 'border-emerald-200 bg-emerald-50/20 dark:border-emerald-950 dark:bg-emerald-950/10'
                    : isMissing
                    ? 'border-rose-200 bg-white dark:border-rose-950/60 dark:bg-slate-900'
                    : isUncertain || isReviewReq
                    ? 'border-amber-200 bg-white dark:border-amber-950/60 dark:bg-slate-900'
                    : 'border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900'
                }`}
              >
                {/* Item Summary Bar */}
                <div className="flex items-center justify-between p-3.5">
                  <div className="flex items-center gap-3 min-w-0">
                    <button
                      type="button"
                      onClick={() => toggleReviewed(item.rule_id)}
                      disabled={savingNotes}
                      className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-md border transition ${
                        isReviewed
                          ? 'border-emerald-600 bg-emerald-600 text-white'
                          : 'border-slate-300 hover:border-indigo-600 dark:border-slate-700'
                      }`}
                      title={isReviewed ? 'Mark as unresolved' : 'Mark as reviewed/verified'}
                    >
                      {isReviewed && <Check className="h-3.5 w-3.5" />}
                    </button>

                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-xs text-slate-900 dark:text-slate-100">
                          {item.title}
                        </span>
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-600 dark:bg-slate-800 dark:text-slate-400">
                          {item.rule_no}
                        </span>
                        {/* Status Badge */}
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                            isDetected
                              ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/80 dark:text-emerald-300'
                              : isMissing
                              ? 'bg-rose-100 text-rose-800 dark:bg-rose-950/80 dark:text-rose-300'
                              : isUncertain
                              ? 'bg-purple-100 text-purple-800 dark:bg-purple-950/80 dark:text-purple-300'
                              : 'bg-amber-100 text-amber-800 dark:bg-amber-950/80 dark:text-amber-300'
                          }`}
                        >
                          {item.status.replace(/_/g, ' ')}
                        </span>
                      </div>
                      <p className="mt-0.5 text-[11px] text-slate-500 truncate dark:text-slate-400">
                        {item.statutory_reference}
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    <button
                      type="button"
                      onClick={() => setExpandedId(isExpanded ? null : item.rule_id)}
                      className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600 dark:hover:bg-slate-800"
                    >
                      {isExpanded ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                    </button>
                  </div>
                </div>

                {/* Expanded Details & Actions */}
                {isExpanded && (
                  <div className="border-t border-slate-100 bg-slate-50/50 p-4 dark:border-slate-800 dark:bg-slate-950/30 space-y-3 text-xs">
                    {/* Detected Value if any */}
                    {item.detected_value && (
                      <div className="rounded-lg bg-white p-2.5 ring-1 ring-slate-200 dark:bg-slate-900 dark:ring-slate-800">
                        <span className="font-semibold text-slate-500 uppercase tracking-wider text-[10px]">
                          Detected Value on Packaging:
                        </span>
                        <p className="mt-1 font-mono text-slate-900 dark:text-slate-100">
                          {item.detected_value}
                        </p>
                      </div>
                    )}

                    {/* Statutory Explanation */}
                    <div>
                      <span className="font-semibold text-slate-600 dark:text-slate-400">
                        Finding Explanation:
                      </span>
                      <p className="mt-0.5 text-slate-700 dark:text-slate-300 leading-relaxed">
                        {item.explanation}
                      </p>
                    </div>

                    {/* Recommended Next Action */}
                    <div className="rounded-xl bg-indigo-50/70 p-3 ring-1 ring-indigo-200/60 dark:bg-indigo-950/30 dark:ring-indigo-900/50">
                      <span className="font-semibold text-indigo-900 dark:text-indigo-300 flex items-center gap-1.5">
                        <Wrench className="h-3.5 w-3.5" /> Recommended Next Action:
                      </span>
                      <p className="mt-1 text-indigo-950 dark:text-indigo-200 leading-relaxed">
                        {item.suggested_action}
                      </p>
                    </div>

                    {/* Action Buttons */}
                    <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-200/60 dark:border-slate-800">
                      {/* Show Evidence Button */}
                      {item.ruleResult && item.ruleResult.evidence && item.ruleResult.evidence.length > 0 && (
                        <button
                          type="button"
                          onClick={() => {
                            if (onShowRule) {
                              const ev = item.ruleResult.evidence[0]
                              onShowRule(item.ruleResult, {
                                imageIndex: ev.image_index || 0,
                                lineIndices: ev.line_indices || [],
                                boxes: ev.bounding_boxes || [],
                              })
                            }
                          }}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 shadow-sm hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
                        >
                          <Eye className="h-3.5 w-3.5 text-indigo-600" /> Show Evidence
                        </button>
                      )}

                      {/* View Applicable Rule Button */}
                      <button
                        type="button"
                        onClick={() => {
                          toast.info(`Statutory Reference: ${item.rule_no}`, item.statutory_reference)
                        }}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 shadow-sm hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
                      >
                        <BookOpen className="h-3.5 w-3.5 text-slate-500" /> View Applicable Rule
                      </button>

                      {/* Rescan Image Button */}
                      {onRescan && (
                        <button
                          type="button"
                          onClick={onRescan}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-900 hover:bg-amber-100 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200"
                        >
                          <RefreshCw className="h-3.5 w-3.5" /> Rescan Image
                        </button>
                      )}

                      {/* Mark / Unmark Resolved Button */}
                      <button
                        type="button"
                        onClick={() => toggleReviewed(item.rule_id)}
                        className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ml-auto ${
                          isReviewed
                            ? 'bg-slate-200 text-slate-700 hover:bg-slate-300 dark:bg-slate-800 dark:text-slate-300'
                            : 'bg-emerald-600 text-white hover:bg-emerald-500'
                        }`}
                      >
                        <FileCheck className="h-3.5 w-3.5" />
                        {isReviewed ? 'Mark Unresolved' : 'Mark Reviewed & Resolved'}
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )
          })
        )}
      </div>
    </section>
  )
}
