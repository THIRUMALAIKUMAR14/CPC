import { useEffect, useState, useCallback } from 'react'
import {
  Calendar,
  CheckCircle2,
  Clock,
  Download,
  Eye,
  FileText,
  Filter,
  Package,
  RefreshCw,
  Search,
  ShieldAlert,
  XCircle,
} from 'lucide-react'
import * as api from '../../api.js'

export default function ScanHistoryView({ onOpenScan, title = 'Scan History', subtitle = 'Previous label screening results from MongoDB' }) {
  const [scans, setScans] = useState([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('')
  const [page, setPage] = useState(0)
  const limit = 20

  const fetchScans = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await api.getScans({
        search: search.trim() || undefined,
        category: category || undefined,
        skip: page * limit,
        limit,
      })
      setScans(data.scans || [])
      setTotal(data.total || 0)
    } catch (err) {
      console.warn('Failed to fetch scans:', err)
      setError(api.errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [search, category, page])

  useEffect(() => {
    fetchScans()
  }, [fetchScans])

  useEffect(() => {
    const handleScanSaved = () => fetchScans()
    window.addEventListener('cpc:scan_saved', handleScanSaved)
    return () => window.removeEventListener('cpc:scan_saved', handleScanSaved)
  }, [fetchScans])

  const formatDate = (isoString) => {
    if (!isoString) return '—'
    try {
      return new Date(isoString).toLocaleString('en-IN', {
        dateStyle: 'medium',
        timeStyle: 'short',
      })
    } catch {
      return isoString
    }
  }

  const getScoreBadge = (score) => {
    if (score == null) return <span className="text-slate-400">—</span>
    if (score >= 80) {
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-bold text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300">
          <CheckCircle2 className="h-3 w-3" /> {score}%
        </span>
      )
    }
    if (score >= 50) {
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-bold text-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
          <Clock className="h-3 w-3" /> {score}%
        </span>
      )
    }
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-rose-100 px-2.5 py-0.5 text-xs font-bold text-rose-800 dark:bg-rose-950/60 dark:text-rose-300">
        <XCircle className="h-3 w-3" /> {score}%
      </span>
    )
  }

  return (
    <div className="space-y-6">
      {/* Header & Controls */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-xl font-bold text-slate-900 dark:text-white">{title}</h2>
          <p className="text-sm text-slate-500 dark:text-slate-400">{subtitle}</p>
        </div>
        <button
          type="button"
          onClick={fetchScans}
          disabled={loading}
          className="inline-flex items-center gap-1.5 self-start sm:self-auto rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 shadow-sm hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {/* Filters */}
      <div className="flex flex-col gap-3 sm:flex-row">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value)
              setPage(0)
            }}
            placeholder="Search by product name, generic name, or scan ID..."
            className="w-full rounded-xl border border-slate-200 bg-white py-2 pl-9 pr-3 text-sm text-slate-900 focus:border-indigo-600 focus:outline-none focus:ring-2 focus:ring-indigo-600/20 dark:border-slate-800 dark:bg-slate-900 dark:text-white"
          />
        </div>
        <div className="relative w-full sm:w-48">
          <Filter className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <select
            value={category}
            onChange={(e) => {
              setCategory(e.target.value)
              setPage(0)
            }}
            className="w-full appearance-none rounded-xl border border-slate-200 bg-white py-2 pl-9 pr-8 text-sm text-slate-900 focus:border-indigo-600 focus:outline-none focus:ring-2 focus:ring-indigo-600/20 dark:border-slate-800 dark:bg-slate-900 dark:text-white"
          >
            <option value="">All Categories</option>
            <option value="food">Food</option>
            <option value="cosmetics">Cosmetics</option>
            <option value="electronics">Electronics</option>
            <option value="general">General Commodity</option>
          </select>
        </div>
      </div>

      {/* Table */}
      <div className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm text-slate-600 dark:text-slate-300">
            <thead className="bg-slate-50 text-xs uppercase tracking-wider text-slate-500 dark:bg-slate-800/60 dark:text-slate-400">
              <tr>
                <th className="px-5 py-3.5 font-semibold">Product Name / Commodity</th>
                <th className="px-4 py-3.5 font-semibold">Category</th>
                <th className="px-4 py-3.5 font-semibold">Compliance Score</th>
                <th className="px-4 py-3.5 font-semibold">Declarations Status</th>
                <th className="px-4 py-3.5 font-semibold">Date & Time</th>
                <th className="px-5 py-3.5 text-right font-semibold">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
              {loading && scans.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-12 text-center text-slate-400">
                    <RefreshCw className="mx-auto h-6 w-6 animate-spin text-indigo-600 mb-2" />
                    Loading scan history from database...
                  </td>
                </tr>
              ) : error ? (
                <tr>
                  <td colSpan={6} className="py-12 text-center text-rose-500">
                    <ShieldAlert className="mx-auto h-8 w-8 text-rose-500 mb-2" />
                    <p className="font-semibold text-sm">Failed to load scan history</p>
                    <p className="text-xs text-rose-400 mt-1">{error}</p>
                    <button
                      type="button"
                      onClick={fetchScans}
                      className="mt-3 inline-flex items-center gap-1.5 rounded-lg bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-100 dark:bg-rose-950/60 dark:text-rose-300"
                    >
                      <RefreshCw className="h-3.5 w-3.5" /> Retry
                    </button>
                  </td>
                </tr>
              ) : scans.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-12 text-center text-slate-400">
                    <Package className="mx-auto h-8 w-8 text-slate-300 dark:text-slate-600 mb-2" />
                    No screening scans found. Perform a scan to view history here.
                  </td>
                </tr>
              ) : (
                scans.map((scan) => {
                  const counts = scan.status_counts || scan.statusCounts || {}
                  const scanId = scan.scan_id || scan.scanId
                  const productName = scan.product_name || scan.productName || 'Unnamed Product'
                  const commonName = scan.common_name || scan.generic_name || scan.commonName || scan.genericName || ''
                  const categoryName = scan.category || 'general'
                  const score = scan.compliance_score ?? scan.complianceScore
                  const createdAt = scan.created_at || scan.createdAt || scan.screened_at || scan.screenedAt

                  const detectedCount = counts.DETECTED ?? scan.detected_count ?? scan.detectedCount ?? 0
                  const missingCount = counts.MISSING ?? scan.missing_count ?? scan.missingCount ?? 0
                  const reviewCount = counts.REVIEW_REQUIRED ?? scan.review_required_count ?? scan.reviewRequiredCount ?? 0

                  return (
                    <tr key={scanId} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40 transition">
                      <td className="px-5 py-4">
                        <div className="font-semibold text-slate-900 dark:text-white">
                          {productName}
                        </div>
                        {commonName && (
                          <div className="text-xs text-slate-400">{commonName}</div>
                        )}
                        <div className="text-[11px] font-mono text-indigo-600 dark:text-indigo-400 mt-0.5">
                          ID: {scanId}
                        </div>
                      </td>
                      <td className="px-4 py-4">
                        <span className="inline-flex rounded-lg bg-slate-100 px-2 py-1 text-xs font-medium text-slate-700 capitalize dark:bg-slate-800 dark:text-slate-300">
                          {categoryName}
                        </span>
                      </td>
                      <td className="px-4 py-4">{getScoreBadge(score)}</td>
                      <td className="px-4 py-4">
                        <div className="flex items-center gap-1.5 text-xs">
                          <span className="text-emerald-700 font-semibold dark:text-emerald-400" title="Detected">
                            {detectedCount} Det
                          </span>
                          <span className="text-slate-300 dark:text-slate-600">·</span>
                          <span className="text-rose-700 font-semibold dark:text-rose-400" title="Missing">
                            {missingCount} Mis
                          </span>
                          <span className="text-slate-300 dark:text-slate-600">·</span>
                          <span className="text-amber-700 font-semibold dark:text-amber-400" title="Review Required">
                            {reviewCount} Rev
                          </span>
                        </div>
                      </td>
                      <td className="px-4 py-4 text-xs text-slate-500 dark:text-slate-400">
                        <div className="flex items-center gap-1.5">
                          <Calendar className="h-3.5 w-3.5" />
                          {formatDate(createdAt)}
                        </div>
                        {scan.user_name && (
                          <div className="text-[11px] text-slate-400 mt-0.5">By {scan.user_name}</div>
                        )}
                      </td>
                      <td className="px-5 py-4 text-right">
                        <div className="flex items-center justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => onOpenScan(scan)}
                            className="inline-flex items-center gap-1 rounded-lg bg-indigo-50 px-2.5 py-1.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-100 dark:bg-indigo-950/60 dark:text-indigo-300 dark:hover:bg-indigo-900 transition"
                            title="Inspect scan results"
                          >
                            <Eye className="h-3.5 w-3.5" />
                            <span>View</span>
                          </button>
                          <a
                            href={api.pdfUrl(scanId)}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800 transition"
                            title="Download PDF report"
                          >
                            <Download className="h-3.5 w-3.5" />
                            <span className="hidden sm:inline">PDF</span>
                          </a>
                        </div>
                      </td>
                    </tr>
                  )
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination summary */}
        {total > limit && (
          <div className="flex items-center justify-between border-t border-slate-200 px-5 py-3 text-xs text-slate-500 dark:border-slate-800">
            <span>
              Showing {scans.length} of {total} scans
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={page === 0}
                onClick={() => setPage((p) => Math.max(0, p - 1))}
                className="rounded-lg border border-slate-200 px-2.5 py-1 font-medium disabled:opacity-40 dark:border-slate-800"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={(page + 1) * limit >= total}
                onClick={() => setPage((p) => p + 1)}
                className="rounded-lg border border-slate-200 px-2.5 py-1 font-medium disabled:opacity-40 dark:border-slate-800"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
