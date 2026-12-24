import { useState } from 'react'
import {
  Layers,
  Upload,
  FileText,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  RefreshCw,
  Search,
  Download,
  Eye,
  FileSpreadsheet,
  AlertCircle,
  X,
} from 'lucide-react'
import * as api from '../../api.js'
import { useToast } from '../common/toastContext.js'

const MAX_BULK_FILES = 20
const MAX_FILE_BYTES = 20 * 1024 * 1024
const ALLOWED_EXTS = ['.jpg', '.jpeg', '.png', '.webp', '.pdf']

export default function BulkScreeningView({ onOpenScan }) {
  const toast = useToast()
  const [files, setFiles] = useState([])
  const [batchName, setBatchName] = useState('')
  const [processing, setProcessing] = useState(false)
  const [uploadProgress, setUploadProgress] = useState(0)
  const [batchResult, setBatchResult] = useState(null)
  const [filterQuery, setFilterQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState('ALL') // ALL | completed | failed

  const handleFileSelect = (selectedList) => {
    const valid = []
    const rejected = []

    for (const f of selectedList) {
      const ext = '.' + f.name.split('.').pop().toLowerCase()
      if (!ALLOWED_EXTS.includes(ext)) {
        rejected.push(`${f.name} (unsupported format)`)
      } else if (f.size > MAX_FILE_BYTES) {
        rejected.push(`${f.name} (exceeds 20MB limit)`)
      } else {
        valid.push(f)
      }
    }

    if (rejected.length > 0) {
      toast.error('Some files were rejected', rejected.slice(0, 3).join(', '))
    }

    setFiles((prev) => {
      const combined = [...prev, ...valid]
      if (combined.length > MAX_BULK_FILES) {
        toast.warning('File limit reached', `Capped at maximum ${MAX_BULK_FILES} files.`)
        return combined.slice(0, MAX_BULK_FILES)
      }
      return combined
    })
  }

  const removeFile = (idx) => {
    setFiles((prev) => prev.filter((_, i) => i !== idx))
  }

  const handleStartBulkScreening = async () => {
    if (!files.length) {
      toast.error('No files', 'Please add at least one product label file.')
      return
    }

    setProcessing(true)
    setUploadProgress(0)
    try {
      const res = await api.bulkAnalyze(files, {}, batchName || 'Bulk Screening Batch', {
        onUploadProgress: (p) => setUploadProgress(Math.round(p * 100)),
      })
      setBatchResult(res)
      toast.success(
        'Bulk Screening Finished',
        `Processed ${res.completed_count} successfully, ${res.failed_count} failed.`
      )
    } catch (err) {
      toast.error('Bulk screening failed', api.errorMessage(err))
    } finally {
      setProcessing(false)
    }
  }

  // Export batch summary as CSV
  const handleExportCSV = () => {
    if (!batchResult || !batchResult.items) return
    const headers = [
      'Item No',
      'Filename',
      'Status',
      'Product Name',
      'Category',
      'Compliance Score',
      'Detected',
      'Missing',
      'Review Required',
      'OCR Uncertain',
      'Quality Status',
      'Scan ID',
      'Error',
    ]

    const rows = batchResult.items.map((it) => [
      it.index + 1,
      `"${it.filename}"`,
      it.status,
      `"${it.product_name || ''}"`,
      `"${it.category || ''}"`,
      it.compliance_score !== null ? `${it.compliance_score}%` : 'N/A',
      it.status_counts?.DETECTED || 0,
      it.status_counts?.MISSING || 0,
      it.status_counts?.REVIEW_REQUIRED || 0,
      it.status_counts?.OCR_UNCERTAIN || 0,
      it.quality_status || 'N/A',
      it.scan_id || '',
      `"${it.error || ''}"`,
    ])

    const csvContent = 'data:text/csv;charset=utf-8,' + [headers.join(','), ...rows.map((e) => e.join(','))].join('\n')
    const encodedUri = encodeURI(csvContent)
    const link = document.createElement('a')
    link.setAttribute('href', encodedUri)
    link.setAttribute('download', `bulk_screening_${batchResult.batch_id}.csv`)
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    toast.success('Export downloaded', 'Batch screening summary CSV saved.')
  }

  const itemsToDisplay = (batchResult?.items || []).filter((item) => {
    if (statusFilter !== 'ALL' && item.status !== statusFilter) return false
    if (filterQuery) {
      const q = filterQuery.toLowerCase()
      const matchName = item.filename?.toLowerCase().includes(q)
      const matchProd = item.product_name?.toLowerCase().includes(q)
      return matchName || matchProd
    }
    return true
  })

  return (
    <div className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 space-y-6">
      {/* Header */}
      <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between border-b border-slate-100 pb-5 dark:border-slate-800">
          <div className="flex items-center gap-3">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600 dark:bg-indigo-950/60 dark:text-indigo-400">
              <Layers className="h-6 w-6" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-xl font-bold text-slate-900 dark:text-slate-100">
                  Bulk Product Screening
                </h1>
                <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-semibold text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300">
                  Batch Queue
                </span>
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Screen multiple packaged commodities in one automated pass with isolated per-product records
              </p>
            </div>
          </div>

          {batchResult && (
            <button
              type="button"
              onClick={handleExportCSV}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-sm hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
            >
              <FileSpreadsheet className="h-4 w-4 text-emerald-600" /> Export Summary CSV
            </button>
          )}
        </div>

        {/* Upload Box if not already reviewed */}
        {!batchResult && (
          <div className="mt-5 space-y-4">
            <div className="flex flex-col sm:flex-row items-center gap-3">
              <input
                type="text"
                placeholder="Optional Batch Name (e.g. Q4 Retail Lineup Audit)"
                value={batchName}
                onChange={(e) => setBatchName(e.target.value)}
                disabled={processing}
                className="w-full sm:w-80 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              />
              <span className="text-xs text-slate-500">
                Limit: Up to {MAX_BULK_FILES} files · Max 20MB per file · JPG, PNG, WebP, PDF
              </span>
            </div>

            {/* Drag & Drop Input */}
            <div
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault()
                handleFileSelect(Array.from(e.dataTransfer.files))
              }}
              className="flex flex-col items-center justify-center rounded-2xl border-2 border-dashed border-slate-300 bg-slate-50/50 p-8 text-center transition hover:border-indigo-400 dark:border-slate-700 dark:bg-slate-950/40"
            >
              <Upload className="h-8 w-8 text-indigo-600 mb-2" />
              <p className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                Drag and drop multiple product label images or PDFs here
              </p>
              <p className="text-[11px] text-slate-400 mt-0.5">
                Each file is processed independently as a unique product scan
              </p>
              <label className="mt-3 cursor-pointer rounded-xl bg-white px-4 py-2 text-xs font-semibold text-indigo-600 shadow-sm ring-1 ring-slate-200 hover:bg-indigo-50 dark:bg-slate-800 dark:ring-slate-700">
                Browse Files
                <input
                  type="file"
                  multiple
                  accept="image/*,application/pdf"
                  className="hidden"
                  onChange={(e) => handleFileSelect(Array.from(e.target.files))}
                  disabled={processing}
                />
              </label>
            </div>

            {/* Selected Files List */}
            {files.length > 0 && (
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                    Selected Files ({files.length} / {MAX_BULK_FILES})
                  </span>
                  <button
                    type="button"
                    onClick={() => setFiles([])}
                    className="text-xs text-rose-600 hover:underline"
                  >
                    Clear All
                  </button>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                  {files.map((file, idx) => (
                    <div
                      key={idx}
                      className="flex items-center justify-between rounded-lg bg-slate-50 px-2.5 py-1.5 text-xs ring-1 ring-slate-200 dark:bg-slate-800 dark:ring-slate-700"
                    >
                      <span className="truncate max-w-[120px] font-mono">{file.name}</span>
                      <button
                        type="button"
                        onClick={() => removeFile(idx)}
                        disabled={processing}
                        className="text-slate-400 hover:text-rose-600"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ))}
                </div>

                <div className="flex justify-end pt-3">
                  <button
                    type="button"
                    disabled={processing}
                    onClick={handleStartBulkScreening}
                    className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-6 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-indigo-500 disabled:opacity-50"
                  >
                    {processing ? (
                      <>
                        <RefreshCw className="h-4 w-4 animate-spin" /> Processing Batch ({uploadProgress}%)...
                      </>
                    ) : (
                      <>
                        <Layers className="h-4 w-4" /> Start Bulk Screening ({files.length} items)
                      </>
                    )}
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Bulk Results Summary & Table */}
      {batchResult && (
        <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900 space-y-6">
          {/* Summary Metric Cards */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
            <div className="rounded-2xl bg-slate-50 p-4 ring-1 ring-slate-200 dark:bg-slate-800 dark:ring-slate-700">
              <span className="text-xs font-semibold text-slate-500">Total Products</span>
              <p className="mt-1 text-2xl font-bold text-slate-900 dark:text-slate-100">
                {batchResult.total_files}
              </p>
            </div>
            <div className="rounded-2xl bg-emerald-50/70 p-4 ring-1 ring-emerald-200 dark:bg-emerald-950/30 dark:ring-emerald-900">
              <span className="text-xs font-semibold text-emerald-700 dark:text-emerald-300">
                Completed
              </span>
              <p className="mt-1 text-2xl font-bold text-emerald-800 dark:text-emerald-200">
                {batchResult.completed_count}
              </p>
            </div>
            <div className="rounded-2xl bg-rose-50/70 p-4 ring-1 ring-rose-200 dark:bg-rose-950/30 dark:ring-rose-900">
              <span className="text-xs font-semibold text-rose-700 dark:text-rose-300">
                Failed
              </span>
              <p className="mt-1 text-2xl font-bold text-rose-800 dark:text-rose-200">
                {batchResult.failed_count}
              </p>
            </div>
            <div className="rounded-2xl bg-indigo-50/70 p-4 ring-1 ring-indigo-200 dark:bg-indigo-950/30 dark:ring-indigo-900">
              <span className="text-xs font-semibold text-indigo-700 dark:text-indigo-300">
                Batch ID
              </span>
              <p className="mt-1 text-xs font-mono font-bold text-indigo-900 dark:text-indigo-200 truncate">
                {batchResult.batch_id}
              </p>
            </div>
          </div>

          {/* Search & Filter Toolbar */}
          <div className="flex flex-col sm:flex-row items-center justify-between gap-3 border-b border-slate-100 pb-4 dark:border-slate-800">
            <div className="relative w-full sm:w-72">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input
                type="text"
                placeholder="Search by filename or product..."
                value={filterQuery}
                onChange={(e) => setFilterQuery(e.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 py-1.5 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              />
            </div>

            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setStatusFilter('ALL')}
                className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                  statusFilter === 'ALL'
                    ? 'bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900'
                    : 'bg-slate-100 text-slate-600 dark:bg-slate-800'
                }`}
              >
                All ({batchResult.items.length})
              </button>
              <button
                type="button"
                onClick={() => setStatusFilter('completed')}
                className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                  statusFilter === 'completed'
                    ? 'bg-emerald-600 text-white'
                    : 'bg-slate-100 text-slate-600 dark:bg-slate-800'
                }`}
              >
                Completed ({batchResult.completed_count})
              </button>
              <button
                type="button"
                onClick={() => setStatusFilter('failed')}
                className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                  statusFilter === 'failed'
                    ? 'bg-rose-600 text-white'
                    : 'bg-slate-100 text-slate-600 dark:bg-slate-800'
                }`}
              >
                Failed ({batchResult.failed_count})
              </button>
            </div>
          </div>

          {/* Items Table */}
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-600 dark:text-slate-400">
              <thead className="bg-slate-50 text-[11px] uppercase tracking-wider text-slate-500 dark:bg-slate-800/60">
                <tr>
                  <th className="px-3 py-2.5">#</th>
                  <th className="px-3 py-2.5">File Name</th>
                  <th className="px-3 py-2.5">Product Name</th>
                  <th className="px-3 py-2.5">Quality</th>
                  <th className="px-3 py-2.5">Score</th>
                  <th className="px-3 py-2.5">Status Summary</th>
                  <th className="px-3 py-2.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {itemsToDisplay.map((item) => (
                  <tr key={item.index} className="hover:bg-slate-50/50 dark:hover:bg-slate-800/40">
                    <td className="px-3 py-3 font-mono">{item.index + 1}</td>
                    <td className="px-3 py-3 font-medium text-slate-900 dark:text-slate-100 max-w-[180px] truncate">
                      {item.filename}
                    </td>
                    <td className="px-3 py-3 max-w-[180px] truncate">
                      {item.product_name || '—'}
                    </td>
                    <td className="px-3 py-3">
                      {item.quality_status ? (
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                            item.quality_status === 'good'
                              ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300'
                              : item.quality_status === 'fair'
                              ? 'bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300'
                              : 'bg-rose-100 text-rose-800 dark:bg-rose-950 dark:text-rose-300'
                          }`}
                        >
                          {item.quality_status.toUpperCase()}
                        </span>
                      ) : (
                        '—'
                      )}
                    </td>
                    <td className="px-3 py-3">
                      {item.status === 'completed' && item.compliance_score !== null ? (
                        <span className="font-bold text-indigo-600 dark:text-indigo-400">
                          {item.compliance_score}%
                        </span>
                      ) : (
                        <span className="text-rose-600 font-semibold">Failed</span>
                      )}
                    </td>
                    <td className="px-3 py-3">
                      {item.status === 'completed' ? (
                        <div className="flex gap-1.5 text-[10px]">
                          <span className="text-emerald-600 font-bold">
                            ✓ {item.status_counts?.DETECTED || 0}
                          </span>
                          <span className="text-rose-600 font-bold">
                            ✗ {item.status_counts?.MISSING || 0}
                          </span>
                          <span className="text-amber-600 font-bold">
                            ! {item.status_counts?.REVIEW_REQUIRED || 0}
                          </span>
                        </div>
                      ) : (
                        <span className="text-rose-600 text-[11px] truncate max-w-[200px] block">
                          {item.error || 'Processing error'}
                        </span>
                      )}
                    </td>
                    <td className="px-3 py-3 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        {item.scan_id && onOpenScan && (
                          <button
                            type="button"
                            onClick={() => onOpenScan({ scan_id: item.scan_id })}
                            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
                          >
                            <Eye className="h-3 w-3" /> View
                          </button>
                        )}
                        {item.scan_id && (
                          <a
                            href={api.pdfUrl(item.scan_id)}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2 py-1 text-[11px] font-semibold text-indigo-600 hover:bg-indigo-50 dark:border-slate-700 dark:bg-slate-800"
                          >
                            <Download className="h-3 w-3" /> PDF
                          </a>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex justify-between items-center pt-4 border-t border-slate-100 dark:border-slate-800">
            <button
              type="button"
              onClick={() => {
                setBatchResult(null)
                setFiles([])
              }}
              className="text-xs text-indigo-600 hover:underline font-semibold"
            >
              ← Screen Another Batch
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
