import clsx from 'clsx'
import { STATUS } from '../../lib/status.js'
import EmptyState from './EmptyState.jsx'
import RuleCard from './RuleCard.jsx'

export default function StatusColumn({ status, rules, total, filtered, targetFor, onShow, onConfirmFacts, onEvidence, className, idPrefix = '' }) {
  const s = STATUS[status]
  const Icon = s.icon
  const headingId = `${idPrefix}col-${status}`
  return (
    <section
      aria-labelledby={headingId}
      data-column={status}
      className={clsx(
        'flex min-w-0 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-slate-50/60 shadow-soft dark:border-slate-800 dark:bg-slate-900/60',
        className,
      )}
    >
      <header className={clsx('sticky top-0 z-10 border-t-4 px-4 py-3', s.border, s.tint)}>
        <div className="flex items-center gap-2">
          <Icon className={clsx('h-5 w-5 shrink-0', s.text)} aria-hidden />
          <h2 id={headingId} className="text-base font-semibold">
            {s.label}
          </h2>
          <span
            className={clsx('ml-auto rounded-full px-2 py-0.5 text-xs font-bold tabular-nums', s.solid)}
            aria-label={filtered ? `${rules.length} shown of ${total}` : `${total} rules`}
          >
            {filtered ? `${rules.length}/${total}` : total}
          </span>
        </div>
        <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">{s.caption}</p>
      </header>
      <div className="scroll-thin flex max-h-[calc(100vh-11rem)] min-h-40 flex-col gap-3 overflow-y-auto p-3">
        {rules.length ? (
          rules.map((r) => (
            <RuleCard
              key={r.rule_id}
              r={r}
              target={targetFor(r)}
              onShow={onShow}
              onConfirmFacts={onConfirmFacts}
              onEvidence={onEvidence}
            />
          ))
        ) : (
          <EmptyState status={status} filtered={filtered && total > 0} />
        )}
      </div>
    </section>
  )
}
