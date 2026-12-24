import { AlertTriangle, Calculator, Check, FileQuestion, X } from 'lucide-react'
import { useEffect } from 'react'

export default function ScoreBreakdownModal({ open, onClose, scoreData }) {
  useEffect(() => {
    if (!open) return undefined
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [open, onClose])

  if (!open) return null

  const {
    score,
    formatted,
    applicable,
    detected,
    missing,
    reviewRequired,
    ocrUncertain,
    notApplicable,
    scorePoints,
  } = scoreData

  const detectedPts = (detected * 1.0).toFixed(1)
  const missingPts = '0.0'
  const reviewPts = (reviewRequired * 0.5).toFixed(1)
  const ocrPts = (ocrUncertain * 0.5).toFixed(1)
  const totalPts = scorePoints.toFixed(1)

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 backdrop-blur-sm bg-slate-950/70 animate-fade-in"
      role="dialog"
      aria-modal="true"
      aria-labelledby="score-breakdown-title"
    >
      <div className="relative w-full max-w-lg rounded-2xl border border-slate-700/80 bg-slate-900 p-6 shadow-2xl text-slate-100">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-800 pb-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-500/10 text-indigo-400 ring-1 ring-indigo-500/20">
              <Calculator className="h-5 w-5" aria-hidden />
            </div>
            <div>
              <h2 id="score-breakdown-title" className="text-lg font-semibold tracking-tight text-white">
                Score Breakdown
              </h2>
              <p className="text-xs text-slate-400">
                Preliminary screening compliance formula
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-slate-200 transition"
            aria-label="Close score breakdown modal"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Content */}
        <div className="mt-5 space-y-4 text-sm">
          {/* Total Applicable Requirements */}
          <div className="flex items-center justify-between rounded-xl bg-slate-800/60 p-3.5 ring-1 ring-slate-700/50">
            <div>
              <span className="font-medium text-slate-200">Total applicable requirements</span>
              <p className="text-xs text-slate-400">Excludes {notApplicable} non-applicable / exempt requirement{notApplicable === 1 ? '' : 's'}</p>
            </div>
            <span className="text-xl font-bold tabular-nums text-white">
              {applicable}
            </span>
          </div>

          {/* Breakdown Items */}
          <div className="divide-y divide-slate-800/80 rounded-xl bg-slate-800/30 p-1 ring-1 ring-slate-800">
            {/* Detected */}
            <div className="flex items-center justify-between px-3.5 py-2.5">
              <div className="flex items-center gap-2 text-emerald-400">
                <Check className="h-4 w-4 stroke-[2.5]" aria-hidden />
                <span className="font-medium text-slate-200">Detected</span>
              </div>
              <div className="text-right">
                <span className="text-xs text-slate-400">{detected} × 1.0 = </span>
                <span className="font-semibold text-emerald-400 tabular-nums">{detectedPts}</span>
              </div>
            </div>

            {/* Missing */}
            <div className="flex items-center justify-between px-3.5 py-2.5">
              <div className="flex items-center gap-2 text-rose-400">
                <X className="h-4 w-4 stroke-[2.5]" aria-hidden />
                <span className="font-medium text-slate-200">Missing</span>
              </div>
              <div className="text-right">
                <span className="text-xs text-slate-400">{missing} × 0 = </span>
                <span className="font-semibold text-rose-400 tabular-nums">{missingPts}</span>
              </div>
            </div>

            {/* Review Required */}
            <div className="flex items-center justify-between px-3.5 py-2.5">
              <div className="flex items-center gap-2 text-amber-400">
                <AlertTriangle className="h-4 w-4 stroke-[2.5]" aria-hidden />
                <span className="font-medium text-slate-200">Review Required</span>
              </div>
              <div className="text-right">
                <span className="text-xs text-slate-400">{reviewRequired} × 0.5 = </span>
                <span className="font-semibold text-amber-400 tabular-nums">{reviewPts}</span>
              </div>
            </div>

            {/* OCR Uncertain */}
            <div className="flex items-center justify-between px-3.5 py-2.5">
              <div className="flex items-center gap-2 text-violet-400">
                <FileQuestion className="h-4 w-4 stroke-[2.5]" aria-hidden />
                <span className="font-medium text-slate-200">OCR Uncertain</span>
              </div>
              <div className="text-right">
                <span className="text-xs text-slate-400">{ocrUncertain} × 0.5 = </span>
                <span className="font-semibold text-violet-400 tabular-nums">{ocrPts}</span>
              </div>
            </div>
          </div>

          {/* Points Subtotal */}
          <div className="flex items-center justify-between px-3 pt-1">
            <span className="font-semibold text-slate-300">Total points</span>
            <span className="text-lg font-bold text-indigo-400 tabular-nums">{totalPts}</span>
          </div>

          {/* Final Score Calculation */}
          <div className="rounded-xl border border-indigo-500/20 bg-indigo-500/10 p-4">
            <div className="flex items-center justify-between">
              <div>
                <span className="text-xs font-semibold uppercase tracking-wider text-indigo-300">
                  Final Score
                </span>
                <p className="mt-0.5 text-xs text-slate-400">
                  {applicable > 0 ? `${totalPts} / ${applicable} × 100` : 'No applicable requirements'}
                </p>
              </div>
              <div className="text-right">
                <span className="text-2xl font-bold tracking-tight text-white tabular-nums">
                  {formatted}
                </span>
                {score !== null && (
                  <span className="text-sm font-semibold text-slate-400"> / 100</span>
                )}
              </div>
            </div>
          </div>

          {/* Footnote */}
          <p className="text-[11px] text-slate-500 italic">
            * NOT_APPLICABLE declarations are excluded from the denominator. This represents preliminary automated screening and is not a formal legal certificate.
          </p>
        </div>

        {/* Footer */}
        <div className="mt-6 flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl bg-slate-800 px-4 py-2 text-xs font-semibold text-slate-200 ring-1 ring-slate-700 hover:bg-slate-700 transition"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  )
}
