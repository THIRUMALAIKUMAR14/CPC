import clsx from 'clsx'
import { ShieldCheck } from 'lucide-react'
import { STATUS, headline } from '../../lib/status.js'

const TONE = {
  EXEMPT: 'from-sky-50 to-white ring-sky-200 text-sky-950 dark:from-sky-950/60 dark:to-slate-900 dark:ring-sky-900 dark:text-sky-50',
  MISSING: 'from-rose-50 to-white ring-rose-200 text-rose-950 dark:from-rose-950/60 dark:to-slate-900 dark:ring-rose-900 dark:text-rose-50',
  OCR_UNCERTAIN:
    'from-violet-50 to-white ring-violet-200 text-violet-950 dark:from-violet-950/60 dark:to-slate-900 dark:ring-violet-900 dark:text-violet-50',
  REVIEW_REQUIRED:
    'from-amber-50 to-white ring-amber-200 text-amber-950 dark:from-amber-950/60 dark:to-slate-900 dark:ring-amber-900 dark:text-amber-50',
  DETECTED:
    'from-emerald-50 to-white ring-emerald-200 text-emerald-950 dark:from-emerald-950/60 dark:to-slate-900 dark:ring-emerald-900 dark:text-emerald-50',
}

export default function HeadlineBanner({ report }) {
  const h = headline(report)
  const s = STATUS[h.tone] ?? { solid: 'bg-sky-600 text-white', icon: ShieldCheck }
  const Icon = s.icon
  return (
    <div className={clsx('flex items-start gap-3 rounded-xl bg-gradient-to-br p-4 ring-1 ring-inset', TONE[h.tone])} role="status">
      <span className={clsx('flex h-10 w-10 shrink-0 items-center justify-center rounded-xl', s.solid)}>
        <Icon className="h-5 w-5" aria-hidden />
      </span>
      <div className="min-w-0">
        <p className="text-base font-semibold">{h.title}</p>
        <p className="mt-0.5 text-sm opacity-80">{h.text}</p>
      </div>
    </div>
  )
}
