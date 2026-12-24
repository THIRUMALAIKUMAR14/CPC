import { Clock, FolderOpen, History, Image, Loader2, Trash2, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import * as api from '../../api.js'
import { clearScanHistory, deleteScanFromHistory, formatScanDate, getScanHistory } from '../../lib/history.js'

export default function ScanHistoryDrawer({ open, onClose, onOpenScan }) {
  const [, setVersion] = useState(0)
  const [dbScans, setDbScans] = useState(null)
  const [loadingDb, setLoadingDb] = useState(false)

  useEffect(() => {
    if (!open) return undefined
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [open, onClose])

  useEffect(() => {
    if (!open) return
    const token = localStorage.getItem('cpc_auth_token')
    if (token) {
      setLoadingDb(true)
      api.getScans({ limit: 50 })
        .then((res) => {
          if (res?.scans) setDbScans(res.scans)
        })
        .catch(() => {})
        .finally(() => setLoadingDb(false))
    }
  }, [open])

  if (!open) return null

  const localHistory = getScanHistory()
  const history = dbScans !== null ? dbScans : localHistory

  const handleDelete = (e, scanId) => {
    e.stopPropagation()
    if (window.confirm('Delete this scan from history?')) {
      deleteScanFromHistory(scanId)
      setVersion((v) => v + 1)
      if (dbScans) {
        setDbScans((prev) => prev.filter((s) => (s.scan_id || s.scanId) !== scanId))
      }
    }
  }

  const handleClearAll = () => {
    if (window.confirm('Clear all local scan history?')) {
      clearScanHistory()
      setVersion((v) => v + 1)
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end backdrop-blur-sm bg-slate-950/70 animate-fade-in"
      role="dialog"
      aria-modal="true"
      aria-labelledby="scan-history-title"
    >
      <div className="flex h-full w-full max-w-md flex-col border-l border-slate-800 bg-slate-900 shadow-2xl text-slate-100">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-800 px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-500/10 text-indigo-400 ring-1 ring-indigo-500/20">
              <History className="h-5 w-5" aria-hidden />
            </div>
            <div>
              <h2 id="scan-history-title" className="text-base font-bold tracking-tight text-white uppercase">
                Scan History
              </h2>
              <p className="text-xs text-slate-400">
                {history.length} saved scan{history.length === 1 ? '' : 's'} {dbScans ? 'in MongoDB' : 'in local storage'}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-slate-200 transition"
            aria-label="Close scan history"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Action bar if local history exists */}
        {localHistory.length > 0 && !dbScans && (
          <div className="flex justify-end border-b border-slate-800/80 px-6 py-2.5">
            <button
              type="button"
              onClick={handleClearAll}
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-rose-400 hover:text-rose-300 transition"
            >
              <Trash2 className="h-3.5 w-3.5" aria-hidden />
              Clear Local History
            </button>
          </div>
        )}

        {/* List of scans */}
        <div className="flex-1 overflow-y-auto p-4 space-y-3">
          {loadingDb && history.length === 0 ? (
            <div className="py-16 text-center text-sm text-slate-400">
              <Loader2 className="mx-auto h-8 w-8 animate-spin text-indigo-500 mb-2" />
              Loading your scan records...
            </div>
          ) : history.length === 0 ? (
            <div className="py-16 text-center text-sm text-slate-500 dark:text-slate-400">
              <Clock className="mx-auto h-10 w-10 text-slate-600 mb-3 opacity-60" aria-hidden />
              No saved scans in history. Completed scans will appear here automatically.
            </div>
          ) : (
            history.map((item) => {
              const scanId = item.scan_id || item.scanId
              const score = item.compliance_score ?? item.complianceScore
              const scoreFormatted = score !== null && score !== undefined ? `${Number(score).toFixed(1)} / 100` : 'N/A'
              const dateVal = item.created_at || item.createdAt || item.screened_at || item.timestamp
              const dateStr = formatScanDate(dateVal)

              const counts = item.status_counts || item.statusCounts || {}
              const det = counts.DETECTED ?? item.detected_count ?? item.detectedCount ?? 0
              const mis = counts.MISSING ?? item.missing_count ?? item.missingCount ?? 0
              const rev = counts.REVIEW_REQUIRED ?? item.review_count ?? item.review_required_count ?? 0

              const countsParts = [
                `${det} Detected`,
                mis ? `${mis} Missing` : null,
                rev ? `${rev} Review` : null,
              ].filter(Boolean)

              const imgCount = item.image_count || item.imageCount || 1

              return (
                <article
                  key={scanId}
                  className="group rounded-2xl border border-slate-800 bg-slate-800/40 p-4 transition hover:border-slate-700 hover:bg-slate-800/70 shadow-soft"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <span className="font-mono text-[11px] font-bold tracking-wider uppercase text-indigo-400">
                        {dateStr}
                      </span>
                      <h3 className="mt-0.5 text-sm font-bold text-white break-words">
                        {item.product_name || item.productName || 'Unnamed Product'}
                      </h3>
                      {(item.common_name || item.generic_name) && (
                        <p className="text-xs text-slate-400">{item.common_name || item.generic_name}</p>
                      )}
                    </div>
                    <span className="shrink-0 rounded-lg bg-indigo-500/10 px-2.5 py-1 text-xs font-bold tabular-nums text-indigo-300 ring-1 ring-indigo-500/20">
                      {scoreFormatted}
                    </span>
                  </div>

                  <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-400">
                    <span>{countsParts.join(' · ')}</span>
                    <span>·</span>
                    <span className="inline-flex items-center gap-1">
                      <Image className="h-3 w-3" aria-hidden />
                      {imgCount} {imgCount === 1 ? 'Photo' : 'Photos'}
                    </span>
                  </div>

                  <div className="mt-4 flex items-center justify-between border-t border-slate-800/80 pt-3">
                    <button
                      type="button"
                      onClick={() => {
                        onOpenScan(item)
                        onClose()
                      }}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500 transition"
                    >
                      <FolderOpen className="h-3.5 w-3.5" aria-hidden />
                      Open
                    </button>
                    {!dbScans && (
                      <button
                        type="button"
                        onClick={(e) => handleDelete(e, scanId)}
                        className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-700/60 hover:text-rose-400 transition"
                        title="Delete from local history"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    )}
                  </div>
                </article>
              )
            })
          )}
        </div>
      </div>
    </div>
  )
}

