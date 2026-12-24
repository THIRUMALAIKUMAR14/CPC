import { Search } from 'lucide-react'
import { useMemo, useState } from 'react'
import Drawer from '../common/Drawer.jsx'
import Skeleton from '../common/Skeleton.jsx'

const CHAPTER = { II: 'Chapter II · retail packages', III: 'Chapter III · wholesale packages', IV: 'Chapter IV · export packages' }

export default function RulesDrawer({ open, onClose, rulesInfo }) {
  const [q, setQ] = useState('')
  const groups = useMemo(() => {
    const rules = rulesInfo?.rules ?? []
    const needle = q.trim().toLowerCase()
    const hit = rules.filter((r) => !needle || `${r.sub_rule} ${r.title} ${r.requirement}`.toLowerCase().includes(needle))
    return Object.entries(CHAPTER)
      .map(([ch, label]) => [label, hit.filter((r) => r.chapter === ch)])
      .filter(([, list]) => list.length)
  }, [rulesInfo, q])
  const meta = rulesInfo?.metadata
  return (
    <Drawer
      open={open}
      onClose={onClose}
      title="Rules reference"
      subtitle={meta ? `${meta.title} · version ${meta.rules_version}` : 'Loading…'}
    >
      {!rulesInfo ? (
        <div className="flex flex-col gap-3">
          {[1, 2, 3, 4].map((i) => (
            <Skeleton key={i} className="h-16" />
          ))}
        </div>
      ) : (
        <>
          <label className="relative mb-4 block">
            <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden />
            <input
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search rules…"
              className="w-full rounded-xl border border-slate-200 bg-white py-2 pr-3 pl-9 text-sm dark:border-slate-700 dark:bg-slate-800"
            />
          </label>
          <p className="mb-4 rounded-xl bg-sky-50 p-3 text-xs text-sky-900 dark:bg-sky-950/40 dark:text-sky-200">
            {meta.purpose} Amendments considered up to {meta.amendments_considered_up_to}.
          </p>
          {groups.map(([label, list]) => (
            <section key={label} className="mb-5">
              <h3 className="mb-2 text-xs font-semibold tracking-wide text-slate-500 uppercase">{label}</h3>
              <ul className="flex flex-col gap-2">
                {list.map((r) => (
                  <li key={r.id} className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-sm font-semibold">{r.title}</p>
                      <span className="shrink-0 rounded-md bg-slate-100 px-1.5 py-0.5 font-mono text-xs dark:bg-slate-800">
                        {r.sub_rule}
                      </span>
                    </div>
                    <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{r.requirement}</p>
                    <p className="mt-1 text-xs text-slate-400">
                      PDF page {r.source_page} · {r.severity} · {r.check_mode} check
                    </p>
                  </li>
                ))}
              </ul>
            </section>
          ))}
          {groups.length === 0 && <p className="text-sm text-slate-500">No rule matches “{q}”.</p>}
        </>
      )}
    </Drawer>
  )
}
