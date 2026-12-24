import clsx from 'clsx'
import { AlertTriangle, Calculator, Check, Info, ScanSearch, ShieldCheck, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { computeComplianceScore } from '../../lib/compliance.js'
import ScoreBreakdownModal from './ScoreBreakdownModal.jsx'

const SCORE_TONE = {
  high: {
    stroke: '#059669',
    text: 'text-emerald-700 dark:text-emerald-300',
    ringText: 'fill-emerald-700 dark:fill-emerald-300',
    badge: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20 dark:bg-emerald-950/40 dark:text-emerald-300',
    bg: 'bg-emerald-500',
  },
  medium: {
    stroke: '#d97706',
    text: 'text-amber-700 dark:text-amber-300',
    ringText: 'fill-amber-700 dark:fill-amber-300',
    badge: 'bg-amber-50 text-amber-800 ring-amber-600/20 dark:bg-amber-950/40 dark:text-amber-300',
    bg: 'bg-amber-500',
  },
  low: {
    stroke: '#e11d48',
    text: 'text-rose-700 dark:text-rose-300',
    ringText: 'fill-rose-700 dark:fill-rose-300',
    badge: 'bg-rose-50 text-rose-800 ring-rose-600/20 dark:bg-rose-950/40 dark:text-rose-300',
    bg: 'bg-rose-500',
  },
  neutral: {
    stroke: '#64748b',
    text: 'text-slate-600 dark:text-slate-400',
    ringText: 'fill-slate-600 dark:fill-slate-400',
    badge: 'bg-slate-100 text-slate-700 ring-slate-500/20 dark:bg-slate-800 dark:text-slate-300',
    bg: 'bg-slate-500',
  },
}

export default function ComplianceScore({ counts }) {
  const [infoOpen, setInfoOpen] = useState(false)
  const [breakdownOpen, setBreakdownOpen] = useState(false)
  const infoRef = useRef(null)

  useEffect(() => {
    if (!infoOpen) return undefined
    const close = (e) => infoRef.current && !infoRef.current.contains(e.target) && setInfoOpen(false)
    const esc = (e) => e.key === 'Escape' && setInfoOpen(false)
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', esc)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', esc)
    }
  }, [infoOpen])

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
  } = computeComplianceScore(counts)

  const tone =
    score === null
      ? SCORE_TONE.neutral
      : score >= 80
        ? SCORE_TONE.high
        : score >= 60
          ? SCORE_TONE.medium
          : SCORE_TONE.low

  const r = 24
  const c = 2 * Math.PI * r
  const progressPercent = score !== null ? Math.min(100, Math.max(0, score)) : 0
  const dashOffset = c - (progressPercent / 100) * c

  return (
    <div
      ref={infoRef}
      className="relative rounded-xl border border-slate-200/80 bg-slate-50/60 p-3.5 transition dark:border-slate-800 dark:bg-slate-800/35"
      aria-label="Compliance Score Section"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <ShieldCheck className="h-4 w-4 text-indigo-600 dark:text-indigo-400" aria-hidden />
          <span className="text-xs font-semibold tracking-wider text-slate-600 uppercase dark:text-slate-300">
            Compliance Score
          </span>
        </div>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setBreakdownOpen(true)}
            className="inline-flex items-center gap-1 rounded-md bg-indigo-50 px-2 py-0.5 text-xs font-semibold text-indigo-700 ring-1 ring-indigo-500/20 transition hover:bg-indigo-100 dark:bg-indigo-950/60 dark:text-indigo-300 dark:ring-indigo-500/30 dark:hover:bg-indigo-900/60"
          >
            <Calculator className="h-3 w-3" aria-hidden />
            Score Breakdown
          </button>
          <button
            type="button"
            onClick={() => setInfoOpen((o) => !o)}
            aria-expanded={infoOpen}
            aria-label="Score calculation details"
            className="rounded p-1 text-slate-400 hover:bg-slate-200/60 hover:text-slate-700 dark:hover:bg-slate-700/60 dark:hover:text-slate-200"
          >
            <Info className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      <div className="mt-2.5 flex items-center gap-4">
        {/* Ring progress indicator */}
        <div className="shrink-0">
          <svg
            width="58"
            height="58"
            viewBox="0 0 58 58"
            role="img"
            aria-label={`Compliance score ${formatted} of 100`}
            className="overflow-visible"
          >
            <circle
              cx="29"
              cy="29"
              r={r}
              fill="none"
              strokeWidth="5.5"
              className="stroke-slate-200 dark:stroke-slate-700/80"
            />
            {score !== null && (
              <circle
                cx="29"
                cy="29"
                r={r}
                fill="none"
                stroke={tone.stroke}
                strokeWidth="5.5"
                strokeLinecap="round"
                strokeDasharray={c}
                strokeDashoffset={dashOffset}
                transform="rotate(-90 29 29)"
                className="transition-all duration-500 ease-out"
              />
            )}
            <text
              x="29"
              y="33.5"
              textAnchor="middle"
              className={clsx('text-[13px] font-bold tracking-tight', tone.ringText)}
            >
              {score !== null ? (Number.isInteger(score) ? `${score}%` : `${score}`) : 'N/A'}
            </text>
          </svg>
        </div>

        {/* Score text */}
        <div className="min-w-0 flex-1">
          <div className="flex items-baseline gap-1.5">
            <span className={clsx('text-2xl font-bold tracking-tight tabular-nums', tone.text)}>
              {formatted}
            </span>
            {score !== null && (
              <span className="text-sm font-semibold text-slate-500 dark:text-slate-400">/ 100</span>
            )}
          </div>
          <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">
            {score !== null ? 'Preliminary screening score' : 'No applicable requirements'}
          </p>
        </div>
      </div>

      {/* Breakdown chips */}
      <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-slate-200/70 pt-2.5 text-xs dark:border-slate-700/60">
        <span
          title="Detected declarations (1.0 point each)"
          className="inline-flex items-center gap-1 rounded-md bg-emerald-50 px-2 py-0.5 font-medium text-emerald-800 ring-1 ring-emerald-600/20 ring-inset dark:bg-emerald-950/50 dark:text-emerald-300"
        >
          <Check className="h-3 w-3 stroke-[2.5]" aria-hidden />
          <span>{detected} Detected</span>
        </span>

        <span
          title="Missing applicable declarations (0 points)"
          className="inline-flex items-center gap-1 rounded-md bg-rose-50 px-2 py-0.5 font-medium text-rose-800 ring-1 ring-rose-600/20 ring-inset dark:bg-rose-950/50 dark:text-rose-300"
        >
          <X className="h-3 w-3 stroke-[2.5]" aria-hidden />
          <span>{missing} Missing</span>
        </span>

        <span
          title="Declarations requiring manual/visual review (0.5 points each)"
          className="inline-flex items-center gap-1 rounded-md bg-amber-50 px-2 py-0.5 font-medium text-amber-800 ring-1 ring-amber-600/20 ring-inset dark:bg-amber-950/50 dark:text-amber-300"
        >
          <AlertTriangle className="h-3 w-3 stroke-[2.5]" aria-hidden />
          <span>{reviewRequired} Review</span>
        </span>

        {ocrUncertain > 0 && (
          <span
            title="OCR uncertain declarations (0.5 points each)"
            className="inline-flex items-center gap-1 rounded-md bg-violet-50 px-2 py-0.5 font-medium text-violet-800 ring-1 ring-violet-600/20 ring-inset dark:bg-violet-950/50 dark:text-violet-300"
          >
            <ScanSearch className="h-3 w-3 stroke-[2.5]" aria-hidden />
            <span>{ocrUncertain} Uncertain</span>
          </span>
        )}
      </div>

      <ScoreBreakdownModal
        open={breakdownOpen}
        onClose={() => setBreakdownOpen(false)}
        counts={counts}
        scoreData={{
          score,
          formatted,
          applicable,
          detected,
          missing,
          reviewRequired,
          ocrUncertain,
          notApplicable,
          scorePoints,
        }}
      />

      {/* Info Popover Modal */}
      {infoOpen && (
        <div
          role="dialog"
          aria-label="Compliance Score Calculation Details"
          className="animate-fade-in absolute top-full left-0 z-30 mt-2 w-[min(24rem,calc(100vw-2rem))] rounded-xl border border-slate-200 bg-white p-4 shadow-lift dark:border-slate-700 dark:bg-slate-900"
        >
          <div className="mb-2 flex items-start justify-between gap-2">
            <div>
              <p className="text-sm font-semibold text-slate-900 dark:text-white">
                Compliance Score Calculation
              </p>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Formula: (Points ÷ Applicable Requirements) × 100
              </p>
            </div>
            <button
              type="button"
              onClick={() => setInfoOpen(false)}
              className="rounded p-1 text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
              aria-label="Close"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="space-y-2 text-xs text-slate-600 dark:text-slate-300">
            <div className="rounded-lg bg-slate-50 p-2.5 dark:bg-slate-800/60">
              <div className="grid grid-cols-2 gap-1.5 font-medium">
                <div>Detected (1.0 pt):</div>
                <div className="text-right font-semibold text-emerald-600 dark:text-emerald-400">
                  {detected} × 1.0 = {detected} pts
                </div>
                <div>Review Required (0.5 pt):</div>
                <div className="text-right font-semibold text-amber-600 dark:text-amber-400">
                  {reviewRequired} × 0.5 = {reviewRequired * 0.5} pts
                </div>
                {ocrUncertain > 0 && (
                  <>
                    <div>OCR Uncertain (0.5 pt):</div>
                    <div className="text-right font-semibold text-violet-600 dark:text-violet-400">
                      {ocrUncertain} × 0.5 = {ocrUncertain * 0.5} pts
                    </div>
                  </>
                )}
                <div>Missing (0 pt):</div>
                <div className="text-right font-semibold text-rose-600 dark:text-rose-400">
                  {missing} × 0 = 0 pts
                </div>
              </div>
              <div className="mt-2 flex justify-between border-t border-slate-200 pt-1.5 font-semibold text-slate-900 dark:border-slate-700 dark:text-white">
                <span>Total Score Points:</span>
                <span>{scorePoints} / {applicable}</span>
              </div>
            </div>

            <p className="text-[11px] text-slate-500 dark:text-slate-400">
              * Excludes {notApplicable} non-applicable rule{notApplicable === 1 ? '' : 's'}. Missing optional or exempt declarations are never penalized.
            </p>

            <p className="border-t border-slate-200 pt-2 text-[11px] text-slate-500 italic dark:border-slate-700 dark:text-slate-400">
              Preliminary screening — not a legal determination.
            </p>
          </div>
        </div>
      )}
    </div>
  )
}
