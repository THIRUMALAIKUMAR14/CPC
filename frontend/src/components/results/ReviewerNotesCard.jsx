import { useState } from 'react'
import { FileBadge, Save, Download, RefreshCw, CheckCircle2, ShieldCheck } from 'lucide-react'
import * as api from '../../api.js'
import { useToast } from '../common/toastContext.js'

export default function ReviewerNotesCard({ report, user }) {
  const toast = useToast()
  const [notes, setNotes] = useState(report?.reviewer_notes || '')
  const [saving, setSaving] = useState(false)
  const [savedSuccess, setSavedSuccess] = useState(false)

  if (!report) return null

  const handleSaveNotes = async () => {
    setSaving(true)
    setSavedSuccess(false)
    try {
      await api.updateScanNotes(report.analysis_id, { notes })
      setSavedSuccess(true)
      toast.success('Notes Saved', 'Reviewer observations saved to persistent scan record.')
      setTimeout(() => setSavedSuccess(false), 3000)
    } catch (err) {
      toast.error('Failed to save notes', api.errorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between border-b border-slate-100 pb-4 dark:border-slate-800">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-950/60 dark:text-indigo-400">
            <FileBadge className="h-5 w-5" />
          </div>
          <div>
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100 flex items-center gap-2">
              Inspection-Ready Evidence Report
              <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-bold text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300">
                Audit Trail
              </span>
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Unique ID: <span className="font-mono text-slate-700 dark:text-slate-300">RPT-{report.analysis_id?.slice(0, 10).toUpperCase()}</span> · Multi-page traceable compliance documentation
            </p>
          </div>
        </div>

        <a
          href={api.pdfUrl(report.analysis_id)}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-indigo-500 transition"
        >
          <Download className="h-4 w-4" /> Download Official PDF Report
        </a>
      </div>

      {/* Reviewer remarks textarea */}
      <div className="mt-4 space-y-2">
        <div className="flex items-center justify-between">
          <label className="text-xs font-semibold text-slate-700 dark:text-slate-300">
            Officer / Reviewer Remarks & Audit Observations
          </label>
          <span className="text-[11px] text-slate-400">
            Included in the Inspection-Ready PDF export
          </span>
        </div>
        <textarea
          rows={3}
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          placeholder="Add official screening remarks, packaging line comments, sample lot references, or inspection directives..."
          className="w-full rounded-xl border border-slate-200 bg-white p-3 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
        />

        <div className="flex items-center justify-between pt-1">
          <div className="flex items-center gap-2 text-[11px] text-slate-500">
            <ShieldCheck className="h-4 w-4 text-emerald-600" />
            <span>
              Reviewer: <strong>{user?.name || 'Authorized Inspector'}</strong> ({user?.organization_name || user?.role || 'Legal Metrology'})
            </span>
          </div>

          <button
            type="button"
            disabled={saving}
            onClick={handleSaveNotes}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          >
            {saving ? (
              <RefreshCw className="h-3.5 w-3.5 animate-spin" />
            ) : savedSuccess ? (
              <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
            ) : (
              <Save className="h-3.5 w-3.5" />
            )}
            {savedSuccess ? 'Saved' : 'Save Remarks'}
          </button>
        </div>
      </div>
    </div>
  )
}
