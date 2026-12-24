import clsx from 'clsx'
import { STATUS } from '../../lib/status.js'

/** Status always shown as icon + text, never colour alone. */
export default function StatusBadge({ status, size = 'sm', className }) {
  const s = STATUS[status]
  const Icon = s.icon
  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1 rounded-full font-medium whitespace-nowrap ring-1 ring-inset',
        size === 'sm' ? 'px-2 py-0.5 text-xs' : 'px-2.5 py-1 text-sm',
        s.badge,
        className,
      )}
    >
      <Icon className={size === 'sm' ? 'h-3.5 w-3.5' : 'h-4 w-4'} aria-hidden />
      {s.label}
    </span>
  )
}
