import clsx from 'clsx'
import { ChevronDown, MinusCircle } from 'lucide-react'
import { useState } from 'react'

export default function NotApplicableAccordion({ rules }) {
  const [open, setOpen] = useState(false)
  if (!rules.length) return null
  return (
    <section className="rounded-2xl border border-slate-200 bg-slate-100/70 dark:border-slate-800 dark:bg-slate-900/50">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-full items-center gap-3 px-5 py-3.5 text-left"
      >
        <MinusCircle className="h-5 w-5 shrink-0 text-slate-500" aria-hidden />
        <span className="text-sm font-semibold text-slate-700 dark:text-slate-300">
          {open ? 'Hide' : 'Show'} {rules.length} rules not applicable to this packet
        </span>
        <ChevronDown className={clsx('ml-auto h-4 w-4 text-slate-500 transition-transform', open && 'rotate-180')} aria-hidden />
      </button>
      <div className={clsx('grid transition-[grid-template-rows] duration-200', open ? 'grid-rows-[1fr]' : 'grid-rows-[0fr]')}>
        <div className="overflow-hidden">
          <ul className="grid gap-2 px-5 pb-5 md:grid-cols-2 xl:grid-cols-3">
            {rules.map((r) => (
              <li key={r.rule_id} className="rounded-xl bg-white p-3 ring-1 ring-slate-200 dark:bg-slate-900 dark:ring-slate-800">
                <div className="flex items-start justify-between gap-2">
                  <p className="text-sm font-medium">{r.title}</p>
                  <span className="shrink-0 rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-600 dark:bg-slate-800 dark:text-slate-400">
                    {r.sub_rule}
                  </span>
                </div>
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{r.reason}</p>
                {r.other_law_note && <p className="mt-1 text-xs text-sky-700 dark:text-sky-300">{r.other_law_note}</p>}
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  )
}
