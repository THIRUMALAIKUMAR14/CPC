import clsx from 'clsx'
import { AlertTriangle, CheckCircle2, Crosshair } from 'lucide-react'
import { EXTRACTED_FIELDS, formatValue, humanize, pct } from '../../lib/format.js'

const STATE = {
  found: { icon: CheckCircle2, label: 'Found', cls: 'text-emerald-600 dark:text-emerald-400' },
  uncertain: { icon: AlertTriangle, label: 'Uncertain', cls: 'text-amber-600 dark:text-amber-400' },
}
const SOURCE = {
  anchor: 'label text',
  pattern: 'pattern',
  presumed: 'presumed',
  reference: 'referenced',
  visual: 'image',
  llm: 'LLM',
  user: 'you',
}

function hasValidValue(v) {
  if (v === null || v === undefined) return false
  if (typeof v === 'string') {
    const s = v.trim().toLowerCase()
    if (s === '' || s === 'not found' || s === 'none' || s === '—' || s === '-' || s === 'null' || s === 'undefined') {
      return false
    }
  }
  if (Array.isArray(v) && v.length === 0) return false
  if (typeof v === 'object' && Object.keys(v).length === 0) return false
  return true
}

export default function ExtractedInfo({ report, onShowLines }) {
  const fields = report?.packet?.fields || {}
  // calibrated: min(OCR confidence, candidate score), never above what OCR itself read
  const calibrated = (name, f) =>
    report.summary?.confidence?.fields?.[name] ?? Math.min(f.confidence, f.score ?? f.confidence)

  const knownKeys = new Set()
  const detectedList = []

  // Preserve canonical display order for known fields that have valid detected values
  for (const [name, label] of EXTRACTED_FIELDS) {
    knownKeys.add(name)
    const f = fields[name]
    if (f && hasValidValue(f.value)) {
      detectedList.push({ name, label, field: f })
    }
  }

  // Also include any other fields detected in packet.fields not explicitly listed in EXTRACTED_FIELDS
  for (const [name, f] of Object.entries(fields)) {
    if (!knownKeys.has(name) && f && hasValidValue(f.value)) {
      detectedList.push({ name, label: humanize(name), field: f })
    }
  }

  if (detectedList.length === 0) {
    return (
      <div className="py-8 text-center text-sm text-slate-500 dark:text-slate-400">
        No declarations were detected from the packet image.
      </div>
    )
  }

  return (
    <dl className="grid gap-x-8 sm:grid-cols-2 xl:grid-cols-3">
      {detectedList.map(({ name, label, field: f }) => {
        const unreadable = f.state === 'uncertain'
        const conf = calibrated(name, f)
        const state = unreadable || conf < 0.8 || f.source === 'llm' ? 'uncertain' : 'found'
        const st = STATE[state]
        const Icon = st.icon

        // Resolve line indices either directly or by fallback text matching
        let indices = f.line_indices?.length ? f.line_indices : []
        if (indices.length === 0 && f.value) {
          const valStr = String(f.value).toLowerCase().trim()
          const matched = (report?.ocr?.lines || []).find(
            (ln) => ln.text.toLowerCase().includes(valStr) || valStr.includes(ln.text.toLowerCase()),
          )
          if (matched) indices = [matched.index]
        }
        const clickable = indices.length > 0

        const handleClick = () => {
          if (clickable) {
            onShowLines(indices, `${label}: ${formatValue(f.value)}`)
          }
        }

        return (
          <div
            key={name}
            onClick={handleClick}
            className={clsx(
              'group flex gap-3 border-b border-slate-100 py-3 transition dark:border-slate-800',
              clickable && 'cursor-pointer hover:bg-slate-50/80 rounded-xl px-2.5 dark:hover:bg-slate-800/40',
            )}
            title={clickable ? `Click to locate "${formatValue(f.value)}" on packet image` : undefined}
          >
            <Icon className={clsx('mt-0.5 h-4 w-4 shrink-0', st.cls)} aria-label={st.label} />
            <div className="min-w-0 flex-1">
              <div className="flex items-center justify-between gap-1">
                <dt className="text-xs font-medium text-slate-500 dark:text-slate-400">{label}</dt>
                {clickable && (
                  <span className="opacity-0 transition-opacity group-hover:opacity-100 text-[10px] font-medium text-indigo-600 dark:text-indigo-400 flex items-center gap-0.5">
                    <Crosshair className="h-2.5 w-2.5" /> Locate
                  </span>
                )}
              </div>
              <dd className="mt-0.5 text-sm font-semibold text-slate-900 break-words dark:text-slate-100">
                {unreadable && !hasValidValue(f.value) ? 'Unreadable' : formatValue(f.value)}
              </dd>
              {unreadable && f.reason && (
                <dd className="mt-0.5 text-xs text-amber-700 dark:text-amber-400">{f.reason}</dd>
              )}
              <dd className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-slate-500 dark:text-slate-400">
                {!unreadable && (
                  <span
                    title={`OCR ${pct(f.confidence)}${f.score != null ? `, candidate score ${pct(f.score)}` : ''}`}
                  >
                    confidence {pct(conf)}
                  </span>
                )}
                <span>from {SOURCE[f.source] || f.source}</span>
                {clickable && (
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation()
                      handleClick()
                    }}
                    className="inline-flex items-center gap-1 font-medium text-indigo-700 hover:underline dark:text-indigo-300"
                  >
                    <Crosshair className="h-3 w-3" aria-hidden /> {unreadable ? 'Show label' : 'Show on image'}
                  </button>
                )}
              </dd>
            </div>
          </div>
        )
      })}
    </dl>
  )
}
