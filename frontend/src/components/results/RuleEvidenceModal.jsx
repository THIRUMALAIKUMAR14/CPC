import clsx from 'clsx'
import { AlertTriangle, BookOpen, Camera, Check, Crosshair, FileText, HelpCircle, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { formatValue } from '../../lib/format.js'
import { STATUS } from '../../lib/status.js'

export default function RuleEvidenceModal({ open, onClose, r, target, onShow, onRetake }) {
  const [activeTab, setActiveTab] = useState('evidence') // 'evidence' | 'rule'

  useEffect(() => {
    if (!open) return undefined
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [open, onClose])

  if (!open || !r) return null

  // Temporary development debug logging
  console.log('[Evidence] clicked', r)
  console.log('[Evidence] opening', r?.rule_id)
  console.log('[Evidence] source image', r?.source_image)
  console.log('[Evidence] OCR box', target)

  const s = STATUS[r.status] || STATUS.REVIEW_REQUIRED
  const isDetected = r.status === 'DETECTED'
  const isMissing = r.status === 'MISSING'
  const isReview = r.status === 'REVIEW_REQUIRED'
  const isUncertain = r.status === 'OCR_UNCERTAIN'

  const detectedVal = r.detected_value ?? r.found_value
  const displayVal = detectedVal != null && detectedVal !== '' ? formatValue(detectedVal) : null

  const confidencePct = r.confidence != null ? Math.round(r.confidence * 100) : null

  // Explainability text
  const evidenceExplanation = (() => {
    if (isDetected) {
      return 'Detected from packet image using PaddleOCR.'
    }
    if (isMissing) {
      return 'This declaration is required by an applicable rule, but no matching declaration was detected on the uploaded packet.'
    }
    if (isReview) {
      return r.reason || 'The declaration was detected, but this requirement needs additional verification.'
    }
    if (isUncertain) {
      return r.reason || 'OCR confidence is below the configured confidence threshold.'
    }
    return r.reason || 'Requirement evaluated against packet declarations.'
  })()

  const handleShowOnImage = (e) => {
    e?.preventDefault()
    e?.stopPropagation()
    if (onShow && target) {
      onShow(r, target)
      onClose()
    }
  }

  const handleRetake = (e) => {
    e?.preventDefault()
    e?.stopPropagation()
    if (onRetake) {
      onRetake()
      onClose()
    }
  }

  const handleBackdropClick = (e) => {
    if (e.target === e.currentTarget) {
      e.preventDefault()
      e.stopPropagation()
      onClose()
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 backdrop-blur-sm bg-slate-950/75"
      role="dialog"
      aria-modal="true"
      aria-labelledby="evidence-modal-title"
      onClick={handleBackdropClick}
    >
      <div
        className="relative w-full max-w-xl rounded-2xl border border-slate-700/80 bg-slate-900 p-6 shadow-2xl text-slate-100 flex flex-col max-h-[90vh]"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-start justify-between border-b border-slate-800 pb-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="font-mono text-xs text-indigo-400 font-semibold">
                {r.sub_rule || (r.rule_no ? `Rule ${r.rule_no}` : 'Rule')}
              </span>
              <span className="text-slate-500">·</span>
              <span className="text-xs uppercase tracking-wide text-slate-400">{r.field || 'Declaration'}</span>
            </div>
            <h2 id="evidence-modal-title" className="mt-1 text-lg font-bold tracking-tight text-white">
              {r.title || 'Rule Evidence & Details'}
            </h2>
          </div>
          <button
            type="button"
            onClick={(e) => {
              e.preventDefault()
              e.stopPropagation()
              onClose()
            }}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-slate-200 transition"
            aria-label="Close evidence modal"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Tabs: Evidence vs View Rule */}
        <div className="mt-4 flex gap-2 border-b border-slate-800 pb-2">
          <button
            type="button"
            onClick={(e) => {
              e.preventDefault()
              e.stopPropagation()
              setActiveTab('evidence')
            }}
            className={clsx(
              'flex items-center gap-2 rounded-lg px-3 py-1.5 text-xs font-semibold transition',
              activeTab === 'evidence'
                ? 'bg-indigo-600 text-white shadow-sm'
                : 'text-slate-400 hover:bg-slate-800 hover:text-slate-200',
            )}
          >
            <FileText className="h-3.5 w-3.5" aria-hidden />
            Rule Evidence & Explanation
          </button>
          <button
            type="button"
            onClick={(e) => {
              e.preventDefault()
              e.stopPropagation()
              setActiveTab('rule')
            }}
            className={clsx(
              'flex items-center gap-2 rounded-lg px-3 py-1.5 text-xs font-semibold transition',
              activeTab === 'rule'
                ? 'bg-indigo-600 text-white shadow-sm'
                : 'text-slate-400 hover:bg-slate-800 hover:text-slate-200',
            )}
          >
            <BookOpen className="h-3.5 w-3.5" aria-hidden />
            View Rule Details
          </button>
        </div>

        {/* Tab 1: Evidence */}
        {activeTab === 'evidence' && (
          <div className="mt-4 space-y-4 overflow-y-auto pr-1 text-sm flex-1">
            {/* Status card */}
            <div className="flex items-center justify-between rounded-xl bg-slate-800/60 p-3.5 ring-1 ring-slate-700/50">
              <span className="font-medium text-slate-300">Status</span>
              <span
                className={clsx(
                  'inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-bold tracking-wider uppercase ring-1 ring-inset',
                  s.badge,
                )}
              >
                {isDetected && <Check className="h-3.5 w-3.5 stroke-[2.5]" />}
                {isMissing && <X className="h-3.5 w-3.5 stroke-[2.5]" />}
                {isReview && <AlertTriangle className="h-3.5 w-3.5 stroke-[2.5]" />}
                {isUncertain && <HelpCircle className="h-3.5 w-3.5 stroke-[2.5]" />}
                {s.label}
              </span>
            </div>

            {/* Detected Value */}
            <div className="rounded-xl bg-slate-800/40 p-3.5 ring-1 ring-slate-800">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Detected Value
              </span>
              <p
                className={clsx(
                  'mt-1 font-mono text-sm break-words',
                  displayVal ? 'font-semibold text-white' : 'text-slate-400 italic',
                )}
              >
                {displayVal || 'Not detected'}
              </p>
            </div>

            {/* Confidence (if available) */}
            {confidencePct != null && (
              <div className="flex items-center justify-between rounded-xl bg-slate-800/40 p-3 ring-1 ring-slate-800 text-xs">
                <span className="font-medium text-slate-300">OCR Confidence</span>
                <span className="font-semibold tabular-nums text-indigo-400">{confidencePct}%</span>
              </div>
            )}

            {/* Rule & Requirement */}
            <div className="rounded-xl bg-slate-800/40 p-3.5 ring-1 ring-slate-800 space-y-2">
              <div>
                <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  {isMissing ? 'Required by' : 'Rule'}
                </span>
                <p className="mt-0.5 text-xs font-medium text-slate-200">
                  {r.rule_no ? `Rule ${r.rule_no}` : r.sub_rule} {r.title ? `(${r.title})` : ''}
                </p>
              </div>
              <div className="border-t border-slate-800 pt-2">
                <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Requirement
                </span>
                <p className="mt-0.5 text-xs text-slate-300">{r.requirement || 'Requirement details are not available for this rule.'}</p>
              </div>
            </div>

            {/* Evidence / Reason */}
            <div className="rounded-xl bg-slate-800/40 p-3.5 ring-1 ring-slate-800">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                {isDetected ? 'Evidence' : 'Reason'}
              </span>
              <p className="mt-1 text-xs text-slate-200 leading-relaxed">{evidenceExplanation}</p>
              {r.reason && r.reason !== evidenceExplanation && (
                <p className="mt-1.5 text-xs text-slate-400 italic border-t border-slate-800/80 pt-1.5">
                  Engine note: {r.reason}
                </p>
              )}
            </div>

            {/* OCR Evidence Snippets if available */}
            {r.evidence && r.evidence.length > 0 && (
              <div className="rounded-xl bg-slate-800/40 p-3.5 ring-1 ring-slate-800">
                <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  OCR Text Snippets
                </span>
                <ul className="mt-2 space-y-1.5">
                  {r.evidence.map((ev, i) => (
                    <li key={i} className="flex items-start justify-between rounded-lg bg-slate-900/80 p-2 font-mono text-xs">
                      <span className="text-slate-200 break-words">{ev.text}</span>
                      {ev.confidence != null && (
                        <span className="text-slate-400 shrink-0 ml-2">
                          {Math.round(ev.confidence * 100)}%
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}

        {/* Tab 2: View Rule Details */}
        {activeTab === 'rule' && (
          <div className="mt-4 space-y-3 overflow-y-auto pr-1 text-sm flex-1">
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-xl bg-slate-800/40 p-3 ring-1 ring-slate-800">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Rule Number
                </span>
                <p className="mt-0.5 text-sm font-bold text-white">{r.sub_rule || r.rule_no || 'N/A'}</p>
              </div>
              <div className="rounded-xl bg-slate-800/40 p-3 ring-1 ring-slate-800">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Applicability
                </span>
                <p className="mt-0.5 text-sm font-semibold text-indigo-400">
                  {r.applicability || (r.status === 'NOT_APPLICABLE' ? 'NOT_APPLICABLE' : 'APPLICABLE')}
                </p>
              </div>
              <div className="rounded-xl bg-slate-800/40 p-3 ring-1 ring-slate-800">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Validation Type
                </span>
                <p className="mt-0.5 text-xs font-mono text-slate-200">{r.validation_type || 'standard'}</p>
              </div>
              <div className="rounded-xl bg-slate-800/40 p-3 ring-1 ring-slate-800">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Current Result
                </span>
                <p className={clsx('mt-0.5 text-xs font-bold uppercase', s.tone)}>
                  {s.label}
                </p>
              </div>
            </div>

            <div className="rounded-xl bg-slate-800/40 p-3.5 ring-1 ring-slate-800">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Requirement
              </span>
              <p className="mt-1 text-xs text-slate-200 leading-relaxed">{r.requirement || 'Requirement details are not available for this rule.'}</p>
            </div>

            {r.source_text && (
              <div className="rounded-xl bg-slate-800/40 p-3.5 ring-1 ring-slate-800">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Source Reference
                </span>
                <blockquote className="mt-1 border-l-2 border-slate-600 pl-3 text-xs italic text-slate-300 leading-relaxed">
                  “{r.source_text}”
                  <footer className="mt-1 text-[11px] not-italic text-slate-400">
                    Rule {r.sub_rule || r.rule_no} {r.source_page ? `· PDF page ${r.source_page}` : ''}
                    {r.chapter ? `· Chapter ${r.chapter}` : ''}
                  </footer>
                </blockquote>
              </div>
            )}
          </div>
        )}

        {/* Modal Action Buttons Footer */}
        <div className="mt-5 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 pt-4">
          <div className="flex items-center gap-2">
            {target ? (
              <button
                type="button"
                onClick={handleShowOnImage}
                className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white shadow-sm hover:bg-indigo-500 transition"
              >
                <Crosshair className="h-3.5 w-3.5" aria-hidden />
                Show on Image
              </button>
            ) : (
              <span className="text-xs text-slate-500 italic">Image evidence is unavailable for this finding.</span>
            )}
            {activeTab === 'evidence' ? (
              <button
                type="button"
                onClick={(e) => {
                  e.preventDefault()
                  e.stopPropagation()
                  setActiveTab('rule')
                }}
                className="inline-flex items-center gap-1.5 rounded-xl bg-slate-800 px-3.5 py-2 text-xs font-semibold text-slate-200 ring-1 ring-slate-700 hover:bg-slate-700 transition"
              >
                <BookOpen className="h-3.5 w-3.5" aria-hidden />
                View Rule
              </button>
            ) : (
              <button
                type="button"
                onClick={(e) => {
                  e.preventDefault()
                  e.stopPropagation()
                  setActiveTab('evidence')
                }}
                className="inline-flex items-center gap-1.5 rounded-xl bg-slate-800 px-3.5 py-2 text-xs font-semibold text-slate-200 ring-1 ring-slate-700 hover:bg-slate-700 transition"
              >
                <FileText className="h-3.5 w-3.5" aria-hidden />
                View Evidence
              </button>
            )}
            {isUncertain && onRetake && (
              <button
                type="button"
                onClick={handleRetake}
                className="inline-flex items-center gap-1.5 rounded-xl bg-amber-600/20 text-amber-300 ring-1 ring-amber-500/30 px-3.5 py-2 text-xs font-semibold hover:bg-amber-600/30 transition"
              >
                <Camera className="h-3.5 w-3.5" aria-hidden />
                Retake Image
              </button>
            )}
          </div>
          <button
            type="button"
            onClick={(e) => {
              e.preventDefault()
              e.stopPropagation()
              onClose()
            }}
            className="rounded-xl bg-slate-800 px-4 py-2 text-xs font-semibold text-slate-300 ring-1 ring-slate-700 hover:bg-slate-700 transition"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  )
}
