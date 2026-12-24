import clsx from 'clsx'
import { Info, Lightbulb, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

const BAND = {
  High: { stroke: '#059669', text: 'text-emerald-700 dark:text-emerald-300', bar: 'bg-emerald-500' },
  Medium: { stroke: '#d97706', text: 'text-amber-700 dark:text-amber-300', bar: 'bg-amber-500' },
  Low: { stroke: '#e11d48', text: 'text-rose-700 dark:text-rose-300', bar: 'bg-rose-500' },
}
const COMPONENTS = [
  ['image_quality', 'Photo quality'],
  ['ocr_clarity', 'OCR clarity'],
  ['extraction', 'Declarations found clearly'],
  ['decisiveness', 'Clear-cut rule outcomes'],
]
const barTone = (v) => (v >= 80 ? 'bg-emerald-500' : v >= 60 ? 'bg-amber-500' : 'bg-rose-500')

export default function ConfidenceGauge({ confidence }) {
  const [open, setOpen] = useState(false)
  const box = useRef(null)
  useEffect(() => {
    if (!open) return undefined
    const close = (e) => box.current && !box.current.contains(e.target) && setOpen(false)
    const esc = (e) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', esc)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', esc)
    }
  }, [open])
  if (!confidence) return null
  const { overall, band } = confidence
  const style = BAND[band]
  const r = 26
  const c = 2 * Math.PI * r
  return (
    <div ref={box} className="relative">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-haspopup="dialog"
        title={confidence.meaning}
        className="flex w-full items-center gap-3 rounded-xl p-2 text-left ring-1 ring-slate-200 transition ring-inset hover:bg-slate-50 dark:ring-slate-700 dark:hover:bg-slate-800/60"
      >
        <svg width="64" height="64" viewBox="0 0 64 64" role="img" aria-label={`Screening confidence ${overall} of 100, ${band}`}>
          <circle cx="32" cy="32" r={r} fill="none" strokeWidth="7" className="stroke-slate-200 dark:stroke-slate-700" />
          <circle
            cx="32"
            cy="32"
            r={r}
            fill="none"
            stroke={style.stroke}
            strokeWidth="7"
            strokeLinecap="round"
            strokeDasharray={`${(overall / 100) * c} ${c}`}
            transform="rotate(-90 32 32)"
          />
          <text x="32" y="37" textAnchor="middle" className="fill-slate-900 text-[16px] font-semibold dark:fill-white">
            {overall}
          </text>
        </svg>
        <div className="min-w-0">
          <p className="flex items-center gap-1 text-xs font-medium text-slate-500 dark:text-slate-400">
            Screening confidence <Info className="h-3.5 w-3.5" aria-hidden />
          </p>
          <p className={clsx('text-sm font-semibold', style.text)}>{band}</p>
          {confidence.note && <p className="truncate text-[11px] text-slate-500 dark:text-slate-400">{confidence.note}</p>}
        </div>
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Screening confidence details"
          className="animate-fade-in absolute right-0 z-30 mt-2 w-[min(22rem,calc(100vw-2rem))] rounded-2xl border border-slate-200 bg-white p-4 shadow-lift dark:border-slate-700 dark:bg-slate-900"
        >
          <div className="mb-2 flex items-start justify-between gap-2">
            <p className="text-sm font-semibold">
              Screening confidence: {overall}/100 · <span className={style.text}>{band}</span>
            </p>
            <button type="button" onClick={() => setOpen(false)} className="rounded p-0.5 text-slate-400 hover:text-slate-700" aria-label="Close">
              <X className="h-4 w-4" />
            </button>
          </div>
          <p className="mb-3 text-xs leading-relaxed text-slate-600 dark:text-slate-400">{confidence.meaning}</p>
          <ul className="flex flex-col gap-2">
            {COMPONENTS.map(([key, label]) => {
              const v = confidence.components[key]
              return (
                <li key={key}>
                  <div className="mb-1 flex justify-between text-xs">
                    <span className="font-medium">{label}</span>
                    <span className="tabular-nums text-slate-500">{v ?? 'n/a'}</span>
                  </div>
                  <div className="h-1.5 rounded-full bg-slate-200 dark:bg-slate-700">
                    {v != null && <div className={clsx('h-1.5 rounded-full', barTone(v))} style={{ width: `${v}%` }} />}
                  </div>
                </li>
              )
            })}
          </ul>
          {confidence.weakest_factor && (
            <p className="mt-3 text-xs">
              <span className="font-semibold">Weakest factor:</span> {confidence.weakest_factor}
            </p>
          )}
          {confidence.tips.length > 0 && (
            <ul className="mt-2 flex flex-col gap-1.5">
              {confidence.tips.map((t) => (
                <li key={t} className="flex gap-1.5 rounded-lg bg-amber-50 px-2 py-1.5 text-xs text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
                  <Lightbulb className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
                  {t}
                </li>
              ))}
            </ul>
          )}
          {confidence.note && <p className="mt-2 text-xs text-sky-700 dark:text-sky-300">{confidence.note}</p>}
        </div>
      )}
    </div>
  )
}
