import clsx from 'clsx'
import { Loader2 } from 'lucide-react'
import { useState } from 'react'
import { EXTRACTED_FIELDS, formatValue, humanize } from '../../lib/format.js'
import Drawer from '../common/Drawer.jsx'

const KEY_FACTS = ['package_type', 'commodity_category', 'physical_form', 'pdp_area_cm2', 'is_imported']
const SOURCE = {
  user: 'set by you',
  auto: 'detected',
  assumed: 'assumed',
  default: 'default',
  unknown: 'unknown',
}
const input =
  'w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800'

function FactInput({ def, value, onChange, label }) {
  if (def.type === 'enum')
    return (
      <select className={input} value={value ?? 'unknown'} onChange={(e) => onChange(e.target.value)} aria-label={label}>
        <option value="unknown">unknown</option>
        {def.values.map((v) => (
          <option key={v} value={v}>
            {humanize(v)}
          </option>
        ))}
      </select>
    )
  if (def.type === 'boolean')
    return (
      <select
        className={input}
        aria-label={label}
        value={value === true ? 'true' : value === false ? 'false' : 'unknown'}
        onChange={(e) => onChange(e.target.value === 'unknown' ? 'unknown' : e.target.value === 'true')}
      >
        <option value="unknown">unknown</option>
        <option value="true">yes</option>
        <option value="false">no</option>
      </select>
    )
  return (
    <input
      type="number"
      min="0"
      step="any"
      aria-label={label}
      className={input}
      placeholder="unknown"
      value={typeof value === 'number' ? value : ''}
      onChange={(e) => onChange(e.target.value === '' ? 'unknown' : Number(e.target.value))}
    />
  )
}

/** Packet details form. Remount (key) when opened so the draft starts from the current report. */
export default function ContextDrawer({ open, onClose, report, factDefinitions, onApply }) {
  const [tab, setTab] = useState('facts')
  const [facts, setFacts] = useState(() => ({ ...(report?.user_facts || {}) }))
  const [fields, setFields] = useState(() => ({ ...(report?.field_overrides || {}) }))
  const [busy, setBusy] = useState(false)
  if (!report || !factDefinitions) return null

  const names = Object.keys(factDefinitions)
  const assumed = names.filter((n) => report.facts.sources[n] === 'assumed' && !KEY_FACTS.includes(n))
  const others = names.filter((n) => !KEY_FACTS.includes(n) && !assumed.includes(n))
  const value = (n) => (n in facts ? facts[n] : report.facts.facts[n])
  const isUnknown = (n) => value(n) === 'unknown' || value(n) == null

  const factRow = (n) => {
    const def = factDefinitions[n]
    const edited = n in facts
    const unknown = isUnknown(n)
    const note = report.facts.notes[n] || def.auto_hint || def.unit_note
    return (
      <div key={n} className="grid grid-cols-[minmax(0,1fr)_10rem] items-center gap-3 py-2">
        <div className="min-w-0">
          <p className="flex items-center gap-2 text-sm font-medium">
            {unknown && <span className="h-2 w-2 shrink-0 rounded-full bg-amber-500" aria-label="unknown" />}
            <span className="truncate">{humanize(n)}</span>
            <span className={clsx('shrink-0 rounded px-1.5 text-[10px] font-semibold uppercase', edited ? 'bg-sky-100 text-sky-800 dark:bg-sky-900/60 dark:text-sky-200' : 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400')}>
              {edited ? 'edited' : SOURCE[report.facts.sources[n]] || ''}
            </span>
          </p>
          <p className={clsx('truncate text-xs', unknown ? 'text-amber-700 dark:text-amber-400' : 'text-slate-500 dark:text-slate-400')} title={note}>
            {unknown ? 'Confirm this to improve accuracy' : note || ' '}
          </p>
        </div>
        <FactInput def={def} label={humanize(n)} value={value(n)} onChange={(v) => setFacts((d) => ({ ...d, [n]: v }))} />
      </div>
    )
  }

  const apply = async () => {
    setBusy(true)
    try {
      await onApply(facts, fields)
      onClose()
    } finally {
      setBusy(false)
    }
  }

  const tabBtn = (id, label) => (
    <button
      type="button"
      role="tab"
      aria-selected={tab === id}
      onClick={() => setTab(id)}
      className={clsx(
        'rounded-lg px-3 py-1.5 text-sm font-medium transition',
        tab === id ? 'bg-white text-slate-900 shadow-soft dark:bg-slate-700 dark:text-white' : 'text-slate-600 hover:text-slate-900 dark:text-slate-400',
      )}
    >
      {label}
    </button>
  )

  return (
    <Drawer
      open={open}
      onClose={onClose}
      title="Edit packet details"
      subtitle="Facts decide which rules apply. Changes re-check the rules without a new OCR run."
      footer={
        <div className="flex items-center justify-end gap-2">
          <button type="button" onClick={onClose} className="rounded-lg px-3 py-2 text-sm font-medium hover:bg-slate-100 dark:hover:bg-slate-800">
            Cancel
          </button>
          <button
            type="button"
            onClick={apply}
            disabled={busy}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-500 disabled:opacity-60"
          >
            {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />} Re-check rules
          </button>
        </div>
      }
    >
      <div role="tablist" className="mb-4 inline-flex gap-1 rounded-xl bg-slate-100 p-1 dark:bg-slate-800">
        {tabBtn('facts', 'Packet facts')}
        {tabBtn('fields', 'Correct extracted values')}
      </div>
      {tab === 'facts' ? (
        <div className="flex flex-col">
          <div className="divide-y divide-slate-100 dark:divide-slate-800">{KEY_FACTS.filter((n) => factDefinitions[n]).map(factRow)}</div>
          <details className="mt-4 rounded-xl border border-slate-200 px-3 dark:border-slate-800">
            <summary className="cursor-pointer py-2.5 text-sm font-semibold">Assumed false — not visible on a label ({assumed.length})</summary>
            <div className="divide-y divide-slate-100 pb-2 dark:divide-slate-800">{assumed.map(factRow)}</div>
          </details>
          <details className="mt-3 rounded-xl border border-slate-200 px-3 dark:border-slate-800">
            <summary className="cursor-pointer py-2.5 text-sm font-semibold">Other facts ({others.length})</summary>
            <div className="divide-y divide-slate-100 pb-2 dark:divide-slate-800">{others.map(factRow)}</div>
          </details>
        </div>
      ) : (
        <div className="flex flex-col gap-3">
          <p className="text-sm text-slate-600 dark:text-slate-400">
            Fix a misread value or type one the OCR missed. Leave empty to keep what was read; tick “not on label” to remove it.
          </p>
          {EXTRACTED_FIELDS.map(([name, label]) => {
            const f = report.packet.fields[name]
            const edited = name in fields
            const removed = edited && fields[name] === ''
            return (
              <div key={name} className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
                <div className="mb-1.5 flex items-center justify-between gap-2">
                  <label htmlFor={`fld-${name}`} className="text-sm font-medium">
                    {label}
                  </label>
                  {f && (
                    <label className="flex items-center gap-1.5 text-xs text-slate-500">
                      <input
                        type="checkbox"
                        checked={removed}
                        onChange={(e) =>
                          setFields((d) => {
                            const next = { ...d }
                            if (e.target.checked) next[name] = ''
                            else delete next[name]
                            return next
                          })
                        }
                      />
                      not on label
                    </label>
                  )}
                </div>
                <input
                  id={`fld-${name}`}
                  className={clsx(input, removed && 'line-through opacity-50', edited && !removed && 'border-sky-400')}
                  disabled={removed}
                  placeholder={f ? formatValue(f.value) : 'not found'}
                  value={edited ? fields[name] : ''}
                  onChange={(e) =>
                    setFields((d) => {
                      const next = { ...d }
                      if (e.target.value === '') delete next[name]
                      else next[name] = e.target.value
                      return next
                    })
                  }
                />
              </div>
            )
          })}
        </div>
      )}
    </Drawer>
  )
}
