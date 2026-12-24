import clsx from 'clsx'
import { AlertTriangle, BookOpen, Check, Crosshair, HelpCircle, Search, X } from 'lucide-react'
import { formatValue } from '../../lib/format.js'
import { STATUS } from '../../lib/status.js'

function escapeRegex(string) {
  return string.replace(/[/\-\\^$*+?.()|[\]{}]/g, '\\$&')
}

export function HighlightText({ text, query }) {
  if (!text) return null
  const str = String(text)
  const trimmed = query.trim()
  if (!trimmed) return <>{str}</>

  const parts = str.split(new RegExp(`(${escapeRegex(trimmed)})`, 'gi'))
  return (
    <>
      {parts.map((part, i) =>
        part.toLowerCase() === trimmed.toLowerCase() ? (
          <mark key={i} className="rounded bg-amber-400/35 px-0.5 font-bold text-amber-200">
            {part}
          </mark>
        ) : (
          part
        ),
      )}
    </>
  )
}

export default function SearchResultsView({ query, report, targets, onShow, onSelectRule, onClear }) {
  const q = query.trim().toLowerCase()
  if (!q) return null

  const isMissingSearch = q === 'missing'
  const isReviewSearch = q === 'review' || q === 'review required'
  const isUncertainSearch = q === 'uncertain' || q === 'ocr uncertain'
  const isDetectedSearch = q === 'detected'

  // Match rules
  const matchedRules = (report.results || []).filter((r) => {
    if (isMissingSearch) return r.status === 'MISSING'
    if (isReviewSearch) return r.status === 'REVIEW_REQUIRED'
    if (isUncertainSearch) return r.status === 'OCR_UNCERTAIN'
    if (isDetectedSearch) return r.status === 'DETECTED'

    const fieldsToSearch = [
      r.rule_id,
      r.rule_no,
      r.sub_rule,
      r.title,
      r.requirement,
      r.field,
      r.reason,
      formatValue(r.detected_value ?? r.found_value),
      r.source_image,
      r.source_text,
    ]

    return fieldsToSearch.some((v) => v && String(v).toLowerCase().includes(q))
  })

  // Match batch info
  const batch = report.batch || report.packet?.batch
  const matchedBatchFields = []
  if (batch) {
    const batchFields = [
      ['batch_number', 'Batch / Lot No.', batch.batch_number],
      ['lot_number', 'Lot No.', batch.lot_number],
      ['manufacture_date', 'Manufacture Date', batch.manufacture_date],
      ['packing_date', 'Packing Date', batch.packing_date],
      ['best_before', 'Best Before', batch.best_before],
      ['expiry_date', 'Expiry Date', batch.expiry_date],
      ['use_by', 'Use By', batch.use_by],
    ]
    for (const [key, label, val] of batchFields) {
      if (val && (label.toLowerCase().includes(q) || String(val).toLowerCase().includes(q) || 'batch lot'.includes(q))) {
        matchedBatchFields.push({ key, label, val })
      }
    }
  }

  // Match product info
  const productName = report.packet?.fields?.product_name?.value
  const genericName = report.packet?.fields?.generic_name?.value
  const productMatched =
    (productName && String(productName).toLowerCase().includes(q)) ||
    (genericName && String(genericName).toLowerCase().includes(q))

  const totalHits = matchedRules.length + matchedBatchFields.length + (productMatched ? 1 : 0)

  return (
    <div className="rounded-2xl border border-indigo-500/30 bg-slate-900/95 p-5 shadow-lift ring-1 ring-indigo-500/20 text-slate-100 animate-fade-in">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-slate-800 pb-3">
        <div className="flex items-center gap-2">
          <Search className="h-4 w-4 text-indigo-400" aria-hidden />
          <h3 className="text-sm font-semibold tracking-tight text-white">
            {isMissingSearch
              ? `Missing Requirements (${matchedRules.length})`
              : `Search Results for "${query}" (${totalHits})`}
          </h3>
        </div>
        <button
          type="button"
          onClick={onClear}
          className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs text-slate-400 hover:bg-slate-800 hover:text-slate-200 transition"
        >
          <X className="h-3.5 w-3.5" /> Clear search
        </button>
      </div>

      {totalHits === 0 ? (
        <p className="py-6 text-center text-xs text-slate-400">
          No rules, declarations, or batch values matched "{query}".
        </p>
      ) : (
        <div className="mt-3 space-y-3 max-h-[60vh] overflow-y-auto pr-1">
          {/* Product match chip if hit */}
          {productMatched && (
            <div className="rounded-xl bg-slate-800/60 p-3 ring-1 ring-slate-700/60 text-xs">
              <span className="font-semibold uppercase tracking-wider text-slate-400">Product Information</span>
              <p className="mt-1 text-sm font-bold text-white">
                <HighlightText text={productName || genericName} query={query} />
              </p>
            </div>
          )}

          {/* Batch matches if any */}
          {matchedBatchFields.length > 0 && (
            <div className="rounded-xl bg-slate-800/60 p-3 ring-1 ring-slate-700/60 text-xs">
              <span className="font-semibold uppercase tracking-wider text-slate-400">Batch / Production Hit</span>
              <div className="mt-1 grid gap-2 sm:grid-cols-2">
                {matchedBatchFields.map(({ key, label, val }) => (
                  <div key={key} className="flex justify-between border-b border-slate-800/80 py-1">
                    <span className="text-slate-400">{label}:</span>
                    <span className="font-semibold text-white">
                      <HighlightText text={val} query={query} />
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Rule hits list */}
          {matchedRules.map((r) => {
            const s = STATUS[r.status] || STATUS.REVIEW_REQUIRED
            const target = targets?.get(r.rule_id)
            const detectedVal = r.detected_value ?? r.found_value
            const valDisplay = detectedVal != null && detectedVal !== '' ? formatValue(detectedVal) : null

            return (
              <div
                key={r.rule_id}
                className="group flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-800/40 p-3.5 transition hover:bg-slate-800/70"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={clsx(
                        'inline-flex items-center gap-1 rounded px-2 py-0.5 font-bold uppercase text-[10px] ring-1 ring-inset',
                        s.badge,
                      )}
                    >
                      {r.status === 'DETECTED' && <Check className="h-3 w-3 stroke-[2.5]" />}
                      {r.status === 'MISSING' && <X className="h-3 w-3 stroke-[2.5]" />}
                      {r.status === 'REVIEW_REQUIRED' && <AlertTriangle className="h-3 w-3 stroke-[2.5]" />}
                      {r.status === 'OCR_UNCERTAIN' && <HelpCircle className="h-3 w-3 stroke-[2.5]" />}
                      {s.label}
                    </span>
                    <span className="font-semibold text-sm text-white">
                      <HighlightText text={r.title} query={query} />
                    </span>
                    <span className="font-mono text-xs text-indigo-400">
                      <HighlightText text={r.sub_rule || `Rule ${r.rule_no}`} query={query} />
                    </span>
                  </div>

                  <p className="mt-1 text-xs text-slate-300">
                    <span className="text-slate-500">Requirement: </span>
                    <HighlightText text={r.requirement} query={query} />
                  </p>

                  {valDisplay && (
                    <p className="mt-1 text-xs text-slate-200">
                      <span className="text-slate-500">Value: </span>
                      <span className="font-semibold text-white">
                        <HighlightText text={valDisplay} query={query} />
                      </span>
                      {r.source_image && (
                        <span className="ml-2 text-slate-400 text-[11px]">
                          (Source: {r.source_image})
                        </span>
                      )}
                    </p>
                  )}
                </div>

                {/* Actions */}
                <div className="flex items-center gap-2 shrink-0 pt-2 sm:pt-0">
                  {target && (
                    <button
                      type="button"
                      onClick={(e) => {
                        e.preventDefault()
                        e.stopPropagation()
                        onShow(r, target)
                      }}
                      className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500 transition"
                    >
                      <Crosshair className="h-3.5 w-3.5" aria-hidden />
                      Show on Image
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={(e) => {
                      e.preventDefault()
                      e.stopPropagation()
                      onSelectRule(r, target)
                    }}
                    className="inline-flex items-center gap-1 rounded-lg bg-slate-800 px-2.5 py-1.5 text-xs font-semibold text-slate-200 ring-1 ring-slate-700 hover:bg-slate-700 transition"
                  >
                    <BookOpen className="h-3.5 w-3.5" aria-hidden />
                    View Rule
                  </button>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
