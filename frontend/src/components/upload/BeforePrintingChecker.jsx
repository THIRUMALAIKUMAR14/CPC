import { useState, useEffect } from 'react'
import {
  Printer,
  FileText,
  Upload,
  GitCompare,
  AlertCircle,
  CheckCircle2,
  Sparkles,
  ArrowRight,
  RefreshCw,
  Sliders,
  History,
} from 'lucide-react'
import * as api from '../../api.js'
import { useToast } from '../common/toastContext.js'
import DropZone from './DropZone.jsx'
import ImageQualityModal from './ImageQualityModal.jsx'

export default function BeforePrintingChecker({ onScreeningComplete, onCompareScans }) {
  const toast = useToast()
  const [activeTab, setActiveTab] = useState('screen') // 'screen' | 'compare'

  // Screening form
  const [draftName, setDraftName] = useState('')
  const [labelVersion, setLabelVersion] = useState('v1.0')
  const [productName, setProductName] = useState('')
  const [notes, setNotes] = useState('')
  const [selectedFile, setSelectedFile] = useState(null)
  const [loading, setLoading] = useState(false)
  const [qualityModalOpen, setQualityModalOpen] = useState(false)

  // Compare form
  const [scansList, setScansList] = useState([])
  const [scan1Id, setScan1Id] = useState('')
  const [scan2Id, setScan2Id] = useState('')
  const [comparing, setComparing] = useState(false)
  const [compareResult, setCompareResult] = useState(null)

  // Load existing pre-printing / draft scans for version comparison
  useEffect(() => {
    if (activeTab === 'compare') {
      api.getScans({ screening_type: 'pre_printing', limit: 20 })
        .then((res) => {
          const items = res.items || res.scans || (Array.isArray(res) ? res : [])
          setScansList(items)
          if (items.length >= 2) {
            setScan1Id(items[1].scan_id || items[1].scanId)
            setScan2Id(items[0].scan_id || items[0].scanId)
          } else if (items.length === 1) {
            setScan2Id(items[0].scan_id || items[0].scanId)
          }
        })
        .catch(() => {})
    }
  }, [activeTab])

  const handleFiles = (files) => {
    if (!files || !files.length) return
    const f = files[0]
    setSelectedFile(f)
    setQualityModalOpen(true)
  }

  const handleExecuteScreening = async () => {
    if (!selectedFile) {
      toast.error('File required', 'Please upload a label artwork image or PDF proof.')
      return
    }

    setLoading(true)
    try {
      const report = await api.analyze(
        [{ file: selectedFile, side: 'Artwork Proof' }],
        {},
        {
          screening_type: 'pre_printing',
          draft_name: draftName || 'Draft Artwork',
          label_version: labelVersion || 'v1.0',
          product_name: productName || '',
          notes: notes || '',
        }
      )
      toast.success('Pre-Printing Screening Completed', `Version ${labelVersion} analyzed successfully.`)
      if (onScreeningComplete) {
        onScreeningComplete(report)
      }
    } catch (err) {
      toast.error('Screening failed', api.errorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  const handleCompare = async () => {
    if (!scan1Id || !scan2Id) {
      toast.error('Select versions', 'Please select both version A and version B to compare.')
      return
    }
    setComparing(true)
    try {
      const res = await api.compareScans(scan1Id, scan2Id)
      setCompareResult(res)
      toast.success('Comparison Complete', `Score delta: ${res.score_delta > 0 ? '+' : ''}${res.score_delta}%`)
    } catch (err) {
      toast.error('Comparison failed', api.errorMessage(err))
    } finally {
      setComparing(false)
    }
  }

  return (
    <div className="mx-auto w-full max-w-5xl px-4 py-8 sm:px-6 space-y-6">
      {/* Title & Statutory Header */}
      <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between border-b border-slate-100 pb-5 dark:border-slate-800">
          <div className="flex items-center gap-3">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600 dark:bg-indigo-950/60 dark:text-indigo-400">
              <Printer className="h-6 w-6" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-xl font-bold text-slate-900 dark:text-slate-100">
                  Before-Printing Label Checker
                </h1>
                <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-semibold text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300">
                  Pre-Printing Proofing
                </span>
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Screen digital packaging proofs & artwork drafts before cylinder engraving or printing
              </p>
            </div>
          </div>

          {/* Tab Switcher */}
          <div className="flex rounded-xl bg-slate-100 p-1 dark:bg-slate-800">
            <button
              type="button"
              onClick={() => setActiveTab('screen')}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                activeTab === 'screen'
                  ? 'bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-slate-100'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400'
              }`}
            >
              Screen New Proof
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('compare')}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                activeTab === 'compare'
                  ? 'bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-slate-100'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400'
              }`}
            >
              Compare Versions
            </button>
          </div>
        </div>

        {/* Disclaimer Notice */}
        <div className="mt-4 rounded-xl bg-amber-50/70 p-3 text-xs text-amber-900 ring-1 ring-amber-200/60 dark:bg-amber-950/20 dark:text-amber-200 dark:ring-amber-900/40">
          <p className="font-semibold">Notice for Packaging Manufacturers, Packers & Importers:</p>
          <p className="mt-0.5">
            This pre-printing screening is an automated decision-support audit under the Legal Metrology (Packaged Commodities) Rules, 2011. It does not constitute official statutory packaging approval or exemption from state inspection.
          </p>
        </div>
      </div>

      {activeTab === 'screen' ? (
        /* Artwork Screening Form */
        <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900 space-y-6">
          <div className="grid gap-4 sm:grid-cols-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Draft Artwork Name
              </label>
              <input
                type="text"
                placeholder="e.g. Toothpaste Carton Proof"
                value={draftName}
                onChange={(e) => setDraftName(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Label Version
              </label>
              <input
                type="text"
                placeholder="e.g. v1.0, Rev-B"
                value={labelVersion}
                onChange={(e) => setLabelVersion(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Product Name / SKU (Optional)
              </label>
              <input
                type="text"
                placeholder="e.g. Premium Blend 500g"
                value={productName}
                onChange={(e) => setProductName(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300">
              Reviewer Notes / Revision Scope
            </label>
            <textarea
              rows={2}
              placeholder="e.g. Changed customer care email and updated manufacturer address per revised factory license."
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>

          {/* Upload DropZone */}
          <div>
            <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-2">
              Upload Label Artwork (JPEG, PNG, WebP or PDF Proof)
            </label>
            <DropZone onFiles={handleFiles} disabled={loading} compact={!!selectedFile} />
          </div>

          {selectedFile && (
            <div className="flex items-center justify-between rounded-xl bg-slate-50 p-3 ring-1 ring-slate-200 dark:bg-slate-800 dark:ring-slate-700">
              <div className="flex items-center gap-2">
                <FileText className="h-5 w-5 text-indigo-600" />
                <div>
                  <p className="text-xs font-semibold text-slate-900 dark:text-slate-100">
                    {selectedFile.name}
                  </p>
                  <p className="text-[11px] text-slate-500">
                    {(selectedFile.size / 1024 / 1024).toFixed(2)} MB · {selectedFile.type || 'Artwork Document'}
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setQualityModalOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
              >
                <Sparkles className="h-3.5 w-3.5 text-indigo-600" /> View Quality Report
              </button>
            </div>
          )}

          {/* Execute Button */}
          <div className="flex justify-end pt-2 border-t border-slate-100 dark:border-slate-800">
            <button
              type="button"
              disabled={!selectedFile || loading}
              onClick={handleExecuteScreening}
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-6 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-indigo-500 disabled:opacity-50"
            >
              {loading ? (
                <>
                  <RefreshCw className="h-4 w-4 animate-spin" /> Screening Proof...
                </>
              ) : (
                <>
                  <Printer className="h-4 w-4" /> Run Pre-Printing Screening
                </>
              )}
            </button>
          </div>
        </div>
      ) : (
        /* Version Comparison Mode */
        <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900 space-y-6">
          <div className="flex items-center gap-2 border-b border-slate-100 pb-3 dark:border-slate-800">
            <GitCompare className="h-5 w-5 text-indigo-600" />
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Compare Two Label Proof Versions
            </h3>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Base Version (Version A)
              </label>
              <select
                value={scan1Id}
                onChange={(e) => setScan1Id(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              >
                <option value="">Select a previous scan/version</option>
                {scansList.map((s) => (
                  <option key={s.scan_id || s.scanId} value={s.scan_id || s.scanId}>
                    {s.product_name || 'Artwork'} - Version: {s.draft_metadata?.label_version || 'v1.0'} (
                    {s.compliance_score || 0}%)
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Revised Version (Version B)
              </label>
              <select
                value={scan2Id}
                onChange={(e) => setScan2Id(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              >
                <option value="">Select a subsequent version</option>
                {scansList.map((s) => (
                  <option key={s.scan_id || s.scanId} value={s.scan_id || s.scanId}>
                    {s.product_name || 'Artwork'} - Version: {s.draft_metadata?.label_version || 'v1.0'} (
                    {s.compliance_score || 0}%)
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex justify-end">
            <button
              type="button"
              disabled={!scan1Id || !scan2Id || comparing}
              onClick={handleCompare}
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              {comparing ? <RefreshCw className="h-4 w-4 animate-spin" /> : <GitCompare className="h-4 w-4" />}
              Compare Differences
            </button>
          </div>

          {/* Comparison Results */}
          {compareResult && (
            <div className="rounded-2xl border border-slate-200 p-4 dark:border-slate-800 space-y-4">
              <div className="flex items-center justify-between border-b border-slate-100 pb-3 dark:border-slate-800">
                <div>
                  <span className="text-xs text-slate-500">Score Delta:</span>
                  <div
                    className={`text-lg font-bold ${
                      compareResult.score_delta > 0
                        ? 'text-emerald-600'
                        : compareResult.score_delta < 0
                        ? 'text-rose-600'
                        : 'text-slate-700'
                    }`}
                  >
                    {compareResult.score_delta > 0 ? `+${compareResult.score_delta}%` : `${compareResult.score_delta}%`}
                  </div>
                </div>
                <div className="text-xs text-slate-500 text-right">
                  <span>Version A: {compareResult.scan_1?.compliance_score}%</span>
                  <span className="mx-2">→</span>
                  <span className="font-semibold text-slate-900 dark:text-slate-100">
                    Version B: {compareResult.scan_2?.compliance_score}%
                  </span>
                </div>
              </div>

              {/* Changed Findings Table */}
              <div className="space-y-2">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Rule Findings Comparison
                </h4>
                <div className="max-h-72 overflow-y-auto space-y-1.5">
                  {compareResult.differences
                    .filter((d) => d.changed)
                    .map((d) => (
                      <div
                        key={d.rule_id}
                        className="flex items-center justify-between rounded-lg bg-slate-50 p-2.5 text-xs ring-1 ring-slate-200/60 dark:bg-slate-800/60 dark:ring-slate-700"
                      >
                        <span className="font-medium text-slate-800 dark:text-slate-200">{d.title}</span>
                        <div className="flex items-center gap-2">
                          <span className="rounded bg-rose-100 px-1.5 py-0.5 text-[10px] font-bold text-rose-800 dark:bg-rose-950 dark:text-rose-300">
                            {d.status_before}
                          </span>
                          <span>→</span>
                          <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-[10px] font-bold text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300">
                            {d.status_after}
                          </span>
                        </div>
                      </div>
                    ))}
                  {compareResult.differences.filter((d) => d.changed).length === 0 && (
                    <p className="text-xs text-slate-500 py-3 text-center">
                      No status changes detected between these two versions.
                    </p>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Quality Modal */}
      <ImageQualityModal
        file={selectedFile}
        open={qualityModalOpen}
        onClose={() => setQualityModalOpen(false)}
        onProceed={() => setQualityModalOpen(false)}
        onReplace={() => {
          setSelectedFile(null)
          setQualityModalOpen(false)
        }}
      />
    </div>
  )
}
