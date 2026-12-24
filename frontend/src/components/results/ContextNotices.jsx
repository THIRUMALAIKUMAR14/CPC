import { Info, SlidersHorizontal, UserRound } from 'lucide-react'
import { humanize } from '../../lib/format.js'
import { exemptionFlag } from '../../lib/status.js'

const DRUG_TEXT =
  'This looks like a drug formulation. Under Rule 26(c) these rules do not apply to drugs covered by DPCO 2013 ' +
  '(except medical devices declared as drugs). Labelling is governed by the Drugs and Cosmetics Rules, 1945. ' +
  'Change the category if this is wrong.'

function Notice({ tone, icon: Icon, children, action, onAction }) {
  const cls =
    tone === 'sky'
      ? 'bg-sky-50 text-sky-950 ring-sky-200 dark:bg-sky-950/40 dark:text-sky-100 dark:ring-sky-900'
      : 'bg-indigo-50 text-indigo-950 ring-indigo-200 dark:bg-indigo-950/40 dark:text-indigo-100 dark:ring-indigo-900'
  return (
    <div role="status" className={`flex flex-col gap-3 rounded-2xl p-4 ring-1 ring-inset sm:flex-row sm:items-center ${cls}`}>
      <Icon className="h-5 w-5 shrink-0 opacity-80" aria-hidden />
      <div className="min-w-0 flex-1 text-sm leading-relaxed">{children}</div>
      {action && (
        <button
          type="button"
          onClick={onAction}
          className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl bg-white px-3.5 py-2 text-sm font-semibold text-slate-800 shadow-soft ring-1 ring-slate-200 ring-inset hover:bg-slate-50 dark:bg-slate-900 dark:text-slate-100 dark:ring-slate-700 dark:hover:bg-slate-800"
        >
          <SlidersHorizontal className="h-4 w-4" aria-hidden /> {action}
        </button>
      )}
    </div>
  )
}

/** Banners that explain WHY the board looks the way it does: an exemption, or facts you chose yourself. */
export default function ContextNotices({ report, onEdit }) {
  const exempt = exemptionFlag(report)
  const { facts, sources } = report.facts
  const userSet = ['package_type', 'commodity_category'].filter((k) => sources[k] === 'user')
  return (
    <div className="flex flex-col gap-3 empty:hidden">
      {exempt?.id === 'R26_c' && (
        <Notice tone="sky" icon={Info} action="Change category" onAction={onEdit}>
          <p className="font-semibold">Drug formulation: Rule 26(c) exemption</p>
          <p>{DRUG_TEXT}</p>
        </Notice>
      )}
      {exempt && exempt.id !== 'R26_c' && (
        <Notice tone="sky" icon={Info} action="Change details" onAction={onEdit}>
          <p className="font-semibold">No label rules apply</p>
          <p>{exempt.message} Change the packet details if this is wrong.</p>
        </Notice>
      )}
      {userSet.length > 0 && (
        <Notice tone="indigo" icon={UserRound} action="Edit packet details" onAction={onEdit}>
          <p>
            {userSet.map((k, i) => (
              <span key={k}>
                {i > 0 && ' and '}
                <span className="font-semibold">{humanize(k)}</span> “{humanize(facts[k])}”
              </span>
            ))}{' '}
            {userSet.length > 1 ? 'were' : 'was'} set by you and {userSet.length > 1 ? 'override' : 'overrides'} automatic
            detection.
            {facts.package_type !== 'retail' && userSet.includes('package_type') &&
              ` With package type “${humanize(facts.package_type)}”, retail (Chapter II) rules do not apply.`}
          </p>
        </Notice>
      )}
    </div>
  )
}
