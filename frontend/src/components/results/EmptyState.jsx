import clsx from 'clsx'
import { STATUS } from '../../lib/status.js'

export default function EmptyState({ status, filtered }) {
  const s = STATUS[status]
  const Icon = s.icon
  return (
    <div className="flex flex-col items-center gap-2 px-4 py-10 text-center">
      <span className={clsx('flex h-11 w-11 items-center justify-center rounded-full', s.tint)}>
        <Icon className={clsx('h-5 w-5', s.text)} aria-hidden />
      </span>
      <p className="text-sm font-semibold">{filtered ? 'No matching rules' : s.empty.title}</p>
      <p className="text-xs text-slate-500 dark:text-slate-400">{filtered ? 'Try a different search or filter.' : s.empty.text}</p>
    </div>
  )
}
