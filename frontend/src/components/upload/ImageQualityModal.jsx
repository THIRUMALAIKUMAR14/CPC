import { useState, useEffect } from 'react'
import { AlertCircle, CheckCircle2, AlertTriangle, RefreshCw, X, ShieldAlert, Sparkles, Eye } from 'lucide-react'
import * as api from '../../api.js'

export default function ImageQualityModal({ file, open, onClose, onProceed, onReplace }) {
  const [loading, setLoading] = useState(false)
  const [qualityReport, setQualityReport] = useState(null)
  const [previewUrl, setPreviewUrl] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (!file || !open) {
      setQualityReport(null)
      setPreviewUrl(null)
      setError(null)
      return
    }

    const url = URL.createObjectURL(file)
    setPreviewUrl(url)

    let cancelled = false
    setLoading(true)
    setError(null)

    api.checkQuality(file)
      .then((res) => {
        if (!cancelled) {
          setQualityReport(res)
          setLoading(false)
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(api.errorMessage(err))
          setLoading(false)
        }
      })

    return () => {
      cancelled = true
      URL.revokeObjectURL(url)
    }
  }, [file, open])

  if (!open) return null

  const isPoor = qualityReport?.overall_status === 'poor'
  const isFair = qualityReport?.overall_status === 'fair'
  const isGood = qualityReport?.overall_status === 'good'

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 p-4 backdrop-blur-sm animate-in fade-in duration-200">
      <div className="relative w-full max-w-2xl overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl dark:border-slate-800 dark:bg-slate-900">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4 dark:border-slate-800">
          <div className="flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
            <h3 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
              Smart Image Quality Checker
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-slate-500 hover:bg-slate-100 hover:text-slate-700 dark:text-slate-400 dark:hover:bg-slate-800"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Content */}
        <div className="max-h-[75vh] overflow-y-auto p-6 space-y-6">
          {loading && (
            <div className="flex flex-col items-center justify-center py-12 space-y-3">
              <RefreshCw className="h-8 w-8 animate-spin text-indigo-600" />
              <p className="text-sm font-medium text-slate-600 dark:text-slate-400">
                Evaluating blur, brightness, glare, resolution & label boundaries...
              </p>
            </div>
          )}

          {error && (
            <div className="rounded-xl bg-rose-50 p-4 text-sm text-rose-800 ring-1 ring-rose-200 ring-inset dark:bg-rose-950/40 dark:text-rose-200 dark:ring-rose-900">
              <p className="font-semibold">Quality check failed</p>
              <p className="mt-1">{error}</p>
            </div>
          )}

          {!loading && qualityReport && (
            <>
              {/* Image Preview & Status Badge */}
              <div className="grid gap-4 sm:grid-cols-2 items-center">
                <div className="relative aspect-video sm:aspect-square overflow-hidden rounded-xl border border-slate-200 bg-slate-100 dark:border-slate-800 dark:bg-slate-950 flex items-center justify-center">
                  {previewUrl && (
                    <img
                      src={previewUrl}
                      alt="Uploaded label preview"
                      className="h-full w-full object-contain"
                    />
                  )}
                  <span className="absolute bottom-2 left-2 rounded bg-slate-900/80 px-2 py-0.5 text-xs font-mono text-white">
                    {qualityReport.metrics?.resolution_px || file.name}
                  </span>
                </div>

                <div className="space-y-4">
                  <div>
                    <span className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                      Overall Assessment
                    </span>
                    <div className="mt-1 flex items-center gap-2">
                      {isGood && (
                        <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-sm font-semibold text-emerald-700 ring-1 ring-emerald-600/20 ring-inset dark:bg-emerald-950/50 dark:text-emerald-300">
                          <CheckCircle2 className="h-4 w-4" /> Acceptable for OCR
                        </span>
                      )}
                      {isFair && (
                        <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-3 py-1 text-sm font-semibold text-amber-700 ring-1 ring-amber-600/20 ring-inset dark:bg-amber-950/50 dark:text-amber-300">
                          <AlertTriangle className="h-4 w-4" /> Quality Warning
                        </span>
                      )}
                      {isPoor && (
                        <span className="inline-flex items-center gap-1.5 rounded-full bg-rose-50 px-3 py-1 text-sm font-semibold text-rose-700 ring-1 ring-rose-600/20 ring-inset dark:bg-rose-950/50 dark:text-rose-300">
                          <ShieldAlert className="h-4 w-4" /> Poor Quality Detected
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="rounded-xl bg-slate-50 p-3.5 text-xs text-slate-700 dark:bg-slate-800/60 dark:text-slate-300 space-y-1">
                    <p className="font-semibold text-slate-900 dark:text-slate-100">Recommended Action:</p>
                    <p>{qualityReport.suggested_action}</p>
                  </div>
                </div>
              </div>

              {/* Detected Issues */}
              {qualityReport.issues && qualityReport.issues.length > 0 && (
                <div className="space-y-2">
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                    Detected Quality Issues ({qualityReport.issues.length})
                  </h4>
                  <ul className="space-y-1.5">
                    {qualityReport.issues.map((issue, idx) => (
                      <li
                        key={idx}
                        className="flex items-start gap-2 rounded-lg bg-amber-50/80 px-3 py-2 text-xs text-amber-900 ring-1 ring-amber-200 ring-inset dark:bg-amber-950/30 dark:text-amber-200 dark:ring-amber-900/40"
                      >
                        <AlertCircle className="h-4 w-4 shrink-0 text-amber-600 mt-0.5" />
                        <span>{issue}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Individual Checks Table */}
              <div className="space-y-2">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  Detailed Verification Metrics
                </h4>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                  {qualityReport.checks &&
                    Object.entries(qualityReport.checks).map(([k, c]) => (
                      <div
                        key={k}
                        className="rounded-xl border border-slate-200 p-2.5 text-xs dark:border-slate-800 dark:bg-slate-950"
                      >
                        <span className="font-medium text-slate-500 capitalize dark:text-slate-400">
                          {k.replace(/_/g, ' ')}
                        </span>
                        <div className="mt-1 flex items-center justify-between">
                          <span
                            className={`font-semibold ${
                              c.status === 'good'
                                ? 'text-emerald-600 dark:text-emerald-400'
                                : c.status === 'warning'
                                ? 'text-amber-600 dark:text-amber-400'
                                : 'text-rose-600 dark:text-rose-400'
                            }`}
                          >
                            {c.status.toUpperCase()}
                          </span>
                          <span className="text-[11px] text-slate-400 font-mono">
                            {c.score !== undefined ? c.score : c.detail || ''}
                          </span>
                        </div>
                      </div>
                    ))}
                </div>
              </div>
            </>
          )}
        </div>

        {/* Footer Actions */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 bg-slate-50 px-6 py-4 dark:border-slate-800 dark:bg-slate-950/60">
          <button
            type="button"
            onClick={() => {
              onClose()
              if (onReplace) onReplace()
            }}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 shadow-sm hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Replace Photo
          </button>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl px-4 py-2 text-xs font-semibold text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={loading}
              onClick={() => {
                onClose()
                if (onProceed) onProceed()
              }}
              className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-5 py-2 text-xs font-semibold text-white shadow-sm hover:bg-indigo-500 disabled:opacity-50"
            >
              {isPoor ? 'Proceed Anyway (Warning)' : 'Proceed with Screening'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
