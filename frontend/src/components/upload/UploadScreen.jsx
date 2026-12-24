import clsx from 'clsx'
import { Camera, ScanLine, Sparkles, X } from 'lucide-react'
import { useState } from 'react'
import { formatBytes, humanize } from '../../lib/format.js'
import { useStore } from '../../state/context.js'
import AnalyzeStepper from './AnalyzeStepper.jsx'
import CameraCapture from './CameraCapture.jsx'
import DropZone from './DropZone.jsx'
import ThumbnailGrid from './ThumbnailGrid.jsx'
import ImageQualityModal from './ImageQualityModal.jsx'

const MAX_FILES = 6
const MAX_BYTES = 10 * 1024 * 1024
const TYPES = ['image/jpeg', 'image/png', 'image/webp']

export default function UploadScreen({ factDefinitions, onAnalyze }) {
  const { state, dispatch, addFiles, removeImage } = useStore()
  const [rejected, setRejected] = useState([])
  const [camera, setCamera] = useState(false)
  const [qualityModalOpen, setQualityModalOpen] = useState(false)
  const [qualityFile, setQualityFile] = useState(null)
  const [facts, setFacts] = useState({ package_type: '', commodity_category: '' })
  const busy = state.phase === 'analyzing'


  const accept = (files) => {
    const ok = []
    const bad = []
    let room = MAX_FILES - state.images.length
    for (const f of files) {
      if (!TYPES.includes(f.type)) bad.push({ name: f.name, reason: 'not a JPG, PNG or WebP image' })
      else if (f.size > MAX_BYTES) bad.push({ name: f.name, reason: `${formatBytes(f.size)} is over 10 MB` })
      else if (room <= 0) bad.push({ name: f.name, reason: `only ${MAX_FILES} photos per packet` })
      else {
        ok.push(f)
        room -= 1
      }
    }
    if (ok.length) addFiles(ok)
    setRejected((r) => [...bad.map((b, i) => ({ ...b, key: `${Date.now()}-${i}` })), ...r].slice(0, 6))
  }

  const select = (name) => {
    const def = factDefinitions?.[name]
    if (!def) return null
    return (
      <label className="flex flex-col gap-1.5 text-xs font-medium text-slate-600 dark:text-slate-400">
        {humanize(name)}
        <select
          value={facts[name]}
          disabled={busy}
          onChange={(e) => setFacts((f) => ({ ...f, [name]: e.target.value }))}
          className="rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
        >
          <option value="">Detect automatically (recommended)</option>
          {def.values.map((v) => (
            <option key={v} value={v}>
              {humanize(v)}
            </option>
          ))}
        </select>
      </label>
    )
  }

  return (
    <main className="mx-auto w-full max-w-5xl px-4 py-8 sm:px-6 sm:py-12">
      <section className="rounded-3xl border border-slate-200 bg-white p-5 shadow-soft sm:p-8 dark:border-slate-800 dark:bg-slate-900">
        <div className="mx-auto mb-8 max-w-2xl text-center">
          <span className="mb-4 inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300">
            <ScanLine className="h-3.5 w-3.5" aria-hidden /> Legal Metrology label screening
          </span>
          <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">Packet Declaration Check</h1>
          <p className="mt-3 text-sm leading-relaxed text-slate-600 sm:text-base dark:text-slate-400">
            Upload photos of the packet (front, back, sides) to screen label declarations under the Legal Metrology
            (Packaged Commodities) Rules, 2011
          </p>
        </div>

        <DropZone onFiles={accept} disabled={busy || state.images.length >= MAX_FILES} compact={state.images.length > 0} />

        <div className="mt-4 flex flex-wrap items-center justify-center gap-3">
          <button
            type="button"
            disabled={busy || state.images.length >= MAX_FILES}
            onClick={() => setCamera(true)}
            className="inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold text-slate-700 ring-1 ring-slate-200 transition ring-inset hover:bg-slate-50 disabled:opacity-50 dark:text-slate-200 dark:ring-slate-700 dark:hover:bg-slate-800"
          >
            <Camera className="h-4 w-4" aria-hidden /> Use camera
          </button>
          <span className="text-xs text-slate-500 dark:text-slate-400">
            {state.images.length}/{MAX_FILES} photos
          </span>
        </div>

        {rejected.length > 0 && (
          <ul className="mt-4 flex flex-wrap justify-center gap-2" aria-label="Rejected files">
            {rejected.map((r) => (
              <li
                key={r.key}
                className="inline-flex items-center gap-1.5 rounded-full bg-rose-50 py-1 pr-1 pl-3 text-xs font-medium text-rose-700 ring-1 ring-rose-200 ring-inset dark:bg-rose-950/50 dark:text-rose-200 dark:ring-rose-900"
              >
                <span className="max-w-48 truncate">{r.name}</span>: {r.reason}
                <button
                  type="button"
                  onClick={() => setRejected((x) => x.filter((y) => y.key !== r.key))}
                  className="rounded-full p-0.5 hover:bg-rose-100 dark:hover:bg-rose-900"
                  aria-label={`Dismiss error for ${r.name}`}
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </li>
            ))}
          </ul>
        )}

        {state.images.length > 0 && (
          <div className="mt-8 border-t border-slate-100 pt-6 dark:border-slate-800">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-base font-semibold">Packet Photos</h2>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  {state.images.length} photo{state.images.length > 1 ? 's' : ''} uploaded · Star the photo showing the main display panel
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    const prim = state.images.find((im) => im.id === state.primaryId) || state.images[0]
                    if (prim?.file) {
                      setQualityFile(prim.file)
                      setQualityModalOpen(true)
                    }
                  }}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50/80 px-2.5 py-1 text-xs font-semibold text-indigo-700 hover:bg-indigo-100 dark:border-indigo-800 dark:bg-indigo-950/50 dark:text-indigo-300 transition"
                >
                  <Sparkles className="h-3.5 w-3.5" /> Check Image Quality
                </button>
                {state.images.map((im) => (
                  <span
                    key={im.id}
                    className="inline-flex items-center gap-1 rounded-md bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-800 ring-1 ring-emerald-600/20 ring-inset dark:bg-emerald-950/40 dark:text-emerald-300"
                  >
                    ✓ {im.side || 'Photo'}
                  </span>
                ))}
              </div>
            </div>
            <ThumbnailGrid
              images={state.images}
              primaryId={state.primaryId}
              disabled={busy}
              onRemove={removeImage}
              onSide={(id, side) => dispatch({ type: 'side', id, side })}
              onPrimary={(id) => dispatch({ type: 'primary', id })}
            />
          </div>
        )}


        <div className="mt-8 border-t border-slate-100 pt-6 dark:border-slate-800">
          {busy ? (
            <AnalyzeStepper step={state.step} />
          ) : (
            <div className="flex flex-col gap-5 sm:flex-row sm:items-end">
              <div className="flex flex-1 flex-col gap-2">
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Override detection only if you are sure: a value you pick here replaces automatic detection for every rule
                (for example, “export” switches off all retail rules).
              </p>
              <div className="grid gap-3 sm:grid-cols-2">
                {select('package_type')}
                {select('commodity_category')}
              </div>
              {(facts.package_type || facts.commodity_category) && (
                <p className="text-xs font-medium text-amber-700 dark:text-amber-400">
                  Override active: {[facts.package_type, facts.commodity_category].filter(Boolean).map(humanize).join(', ')} will be used instead of detection.
                </p>
              )}
              </div>
              <button
                type="button"
                disabled={!state.images.length}
                onClick={() => onAnalyze(Object.fromEntries(Object.entries(facts).filter(([, v]) => v)))}
                className={clsx(
                  'inline-flex items-center justify-center gap-2 rounded-xl px-6 py-2.5 text-sm font-semibold shadow-soft transition',
                  state.images.length
                    ? 'bg-indigo-600 text-white hover:-translate-y-0.5 hover:bg-indigo-500 hover:shadow-lift'
                    : 'cursor-not-allowed bg-slate-200 text-slate-500 dark:bg-slate-800',
                )}
              >
                <ScanLine className="h-4 w-4" aria-hidden /> Analyze packet
              </button>
            </div>
          )}
        </div>
      </section>
      <CameraCapture open={camera} onClose={() => setCamera(false)} onCapture={accept} />
      <ImageQualityModal
        file={qualityFile}
        open={qualityModalOpen}
        onClose={() => setQualityModalOpen(false)}
        onProceed={() => setQualityModalOpen(false)}
        onReplace={() => {
          if (qualityFile) {
            const match = state.images.find((im) => im.file === qualityFile || im.name === qualityFile.name)
            if (match) removeImage(match.id)
          }
          setQualityModalOpen(false)
        }}
      />
    </main>
  )
}
