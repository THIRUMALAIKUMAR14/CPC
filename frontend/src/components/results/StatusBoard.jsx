import clsx from 'clsx'
import { useMemo, useRef, useState } from 'react'
import { evidenceTarget } from '../../lib/evidence.js'
import { formatValue, ruleNumberKey } from '../../lib/format.js'
import { BOARD_STATUSES, STATUS, isVisualOrManual } from '../../lib/status.js'
import NotApplicableAccordion from './NotApplicableAccordion.jsx'
import ResultsToolbar from './ResultsToolbar.jsx'
import RuleEvidenceModal from './RuleEvidenceModal.jsx'
import SearchResultsView from './SearchResultsView.jsx'
import StatusColumn from './StatusColumn.jsx'

const bySeverityThenNumber = (a, b) =>
  (a.severity === 'mandatory' ? 0 : 1) - (b.severity === 'mandatory' ? 0 : 1) ||
  ruleNumberKey(a.sub_rule).localeCompare(ruleNumberKey(b.sub_rule))

export default function StatusBoard({ report, onShow, onConfirmFacts }) {
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('all')
  const [tab, setTab] = useState(() => (report.summary.counts.MISSING ? 'MISSING' : 'DETECTED'))
  const [evidenceRule, setEvidenceRule] = useState(null)
  const [evidenceTargetItem, setEvidenceTargetItem] = useState(null)
  const touch = useRef(null)

  const filtered = query.trim() !== '' || filter !== 'all'
  const columns = useMemo(() => {
    const q = query.trim().toLowerCase()
    const keep = (r) =>
      (filter === 'all' || (filter === 'mandatory' && r.severity === 'mandatory') || (filter === 'visual' && isVisualOrManual(r))) &&
      (!q || `${r.sub_rule} ${r.title} ${r.reason} ${formatValue(r.found_value)}`.toLowerCase().includes(q))
    const out = Object.fromEntries(BOARD_STATUSES.map((s) => [s, []]))
    const na = []
    for (const r of report.results) {
      if (r.status === 'NOT_APPLICABLE') na.push(r)
      else if (keep(r)) out[r.status].push(r)
    }
    for (const s of BOARD_STATUSES) out[s].sort(bySeverityThenNumber)
    return { ...out, NOT_APPLICABLE: na.sort(bySeverityThenNumber) }
  }, [report, query, filter])

  const targets = useMemo(() => new Map(report.results.map((r) => [r.rule_id, evidenceTarget(r, report)])), [report])
  const column = (s, idPrefix) => (
    <StatusColumn
      key={s}
      status={s}
      rules={columns[s]}
      total={report.summary.counts[s] ?? 0}
      filtered={filtered}
      targetFor={(r) => targets.get(r.rule_id)}
      onShow={onShow}
      onConfirmFacts={onConfirmFacts}
      onEvidence={(r, t) => {
        setEvidenceRule(r)
        setEvidenceTargetItem(t)
      }}
      idPrefix={idPrefix}
    />
  )

  const swipe = (dx) => {
    const i = BOARD_STATUSES.indexOf(tab)
    const next = BOARD_STATUSES[i + (dx < 0 ? 1 : -1)]
    if (next) setTab(next)
  }

  return (
    <div className="flex flex-col gap-4">
      <ResultsToolbar query={query} onQuery={setQuery} filter={filter} onFilter={setFilter} />

      {query.trim() !== '' && (
        <SearchResultsView
          query={query}
          report={report}
          targets={targets}
          onShow={onShow}
          onSelectRule={(r, t) => {
            setEvidenceRule(r)
            setEvidenceTargetItem(t)
          }}
          onClear={() => setQuery('')}
        />
      )}

      {/* < 768px: one column at a time behind a tab bar */}
      <div className="md:hidden">
        <div role="tablist" aria-label="Result status" className="no-scrollbar -mx-4 mb-3 flex gap-2 overflow-x-auto px-4">
          {BOARD_STATUSES.map((s) => {
            const Icon = STATUS[s].icon
            const active = tab === s
            return (
              <button
                key={s}
                type="button"
                role="tab"
                aria-selected={active}
                aria-controls={`panel-${s}`}
                onClick={() => setTab(s)}
                className={clsx(
                  'inline-flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold transition',
                  active ? STATUS[s].solid : 'bg-white text-slate-700 ring-1 ring-slate-200 ring-inset dark:bg-slate-900 dark:text-slate-300 dark:ring-slate-700',
                )}
              >
                <Icon className="h-3.5 w-3.5" aria-hidden />
                {STATUS[s].label}
                <span className={clsx('rounded-full px-1.5 tabular-nums', active ? 'bg-white/25' : 'bg-slate-100 dark:bg-slate-800')}>
                  {report.summary.counts[s] ?? 0}
                </span>
              </button>
            )
          })}
        </div>
        <div
          id={`panel-${tab}`}
          role="tabpanel"
          onTouchStart={(e) => (touch.current = e.touches[0].clientX)}
          onTouchEnd={(e) => {
            if (touch.current == null) return
            const dx = e.changedTouches[0].clientX - touch.current
            touch.current = null
            if (Math.abs(dx) > 60) swipe(dx)
          }}
        >
          {column(tab, 'm-')}
        </div>
      </div>

      {/* >= 768px: 2 x 2; >= 1280px: four columns side by side */}
      <div className="hidden gap-6 md:grid md:grid-cols-2 xl:grid-cols-4">{BOARD_STATUSES.map((s) => column(s))}</div>

      <NotApplicableAccordion rules={columns.NOT_APPLICABLE} />

      {evidenceRule && (
        <RuleEvidenceModal
          open={true}
          onClose={() => {
            setEvidenceRule(null)
            setEvidenceTargetItem(null)
          }}
          r={evidenceRule}
          target={evidenceTargetItem}
          onShow={onShow}
        />
      )}
    </div>
  )
}
