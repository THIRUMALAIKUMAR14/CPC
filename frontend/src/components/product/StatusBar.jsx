import clsx from 'clsx'
import { BOARD_STATUSES, STATUS } from '../../lib/status.js'

/** Segmented bar with the share of the four board statuses (not-applicable rules excluded). */
export default function StatusBar({ counts }) {
  const total = BOARD_STATUSES.reduce((n, s) => n + (counts[s] || 0), 0)
  return (
    <div>
      <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800" role="img"
        aria-label={BOARD_STATUSES.map((s) => `${STATUS[s].label} ${counts[s] || 0}`).join(', ')}>
        {total > 0 &&
          BOARD_STATUSES.map((s) =>
            counts[s] ? (
              <span key={s} className={clsx('h-full transition-all', STATUS[s].bar)} style={{ width: `${(counts[s] / total) * 100}%` }} />
            ) : null,
          )}
      </div>
      <ul className="mt-2.5 grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
        {BOARD_STATUSES.map((s) => {
          const Icon = STATUS[s].icon
          return (
            <li key={s} className="flex items-center gap-1.5">
              <Icon className={clsx('h-3.5 w-3.5', STATUS[s].text)} aria-hidden />
              <span className="text-slate-600 dark:text-slate-400">{STATUS[s].label}</span>
              <span className="ml-auto font-semibold tabular-nums">{counts[s] || 0}</span>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
