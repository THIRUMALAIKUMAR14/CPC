import clsx from 'clsx'
import { Check, Loader2 } from 'lucide-react'
import { BOARD_STATUSES, STATUS } from '../../lib/status.js'
import Skeleton from '../common/Skeleton.jsx'

const STEPS = [
  'Uploading...',
  'Preparing image...',
  'Reading text...',
  'Extracting information...',
  'Checking rules...',
  'Calculating score...',
  'Complete',
]

export default function AnalyzeStepper({ step }) {
  const currentStep = Math.max(1, Math.min(step, STEPS.length))

  return (
    <div className="flex flex-col gap-6" aria-live="polite">
      {/* Active Stage Banner */}
      <div className="flex items-center justify-between rounded-xl bg-indigo-950/40 border border-indigo-800/50 px-4 py-3 text-sm">
        <div className="flex items-center gap-2.5">
          <Loader2 className="h-4 w-4 animate-spin text-indigo-400" aria-hidden />
          <span className="font-semibold text-white">Stage {currentStep} of {STEPS.length}:</span>
          <span className="text-indigo-200">{STEPS[currentStep - 1]}</span>
        </div>
        <span className="text-xs font-mono text-indigo-300">Processing Packet</span>
      </div>

      {/* Real Stage Indicator Badges */}
      <ol className="flex flex-wrap items-center gap-2">
        {STEPS.map((label, i) => {
          const n = i + 1
          const done = step > n
          const active = step === n
          return (
            <li
              key={label}
              className={clsx(
                'flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs font-medium transition',
                done && 'bg-emerald-950/50 text-emerald-300 border border-emerald-800/40',
                active && 'bg-indigo-600/30 text-indigo-200 border border-indigo-500/60 ring-2 ring-indigo-500/20',
                !done && !active && 'bg-slate-900/60 text-slate-500 border border-slate-800',
              )}
            >
              <span
                className={clsx(
                  'flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-[10px] font-bold',
                  done && 'bg-emerald-500 text-slate-950',
                  active && 'bg-indigo-400 text-slate-950',
                  !done && !active && 'bg-slate-800 text-slate-400',
                )}
              >
                {done ? <Check className="h-2.5 w-2.5 stroke-[3]" aria-hidden /> : n}
              </span>
              <span>{label}</span>
            </li>
          )
        })}
      </ol>
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4" aria-hidden>
        {BOARD_STATUSES.map((s) => (
          <div key={s} className={clsx('rounded-xl border-t-4 bg-white p-3 ring-1 ring-slate-200 dark:bg-slate-900 dark:ring-slate-800', STATUS[s].border)}>
            <Skeleton className="mb-3 h-4 w-24" />
            <Skeleton className="mb-2 h-12" />
            <Skeleton className="h-12" />
          </div>
        ))}
      </div>
    </div>
  )
}
