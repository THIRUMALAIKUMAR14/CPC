import clsx from 'clsx'
import { Camera, Check, ChevronDown, Crosshair, FileText, Info, Minus, SlidersHorizontal, X } from 'lucide-react'
import { useId, useState } from 'react'
import { formatValue, humanize } from '../../lib/format.js'
import { STATUS } from '../../lib/status.js'

function ConfidenceBar({ value }) {
  const pctValue = Math.round(value * 100)
  const tone = value >= 0.8 ? 'bg-emerald-500' : value >= 0.6 ? 'bg-amber-500' : 'bg-rose-500'
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 flex-1 rounded-full bg-slate-200 dark:bg-slate-700">
        <div className={clsx('h-1.5 rounded-full', tone)} style={{ width: `${pctValue}%` }} />
      </div>
      <span className="w-9 text-right text-xs tabular-nums text-slate-600 dark:text-slate-400">{pctValue}%</span>
    </div>
  )
}

const CHECK_ICON = { true: Check, false: X, null: Minus }

export default function RuleCard({ r, target, onShow, onConfirmFacts, onEvidence }) {
  const [open, setOpen] = useState(false)
  const detailsId = useId()

  const handleEvidenceClick = (e) => {
    e.preventDefault()
    e.stopPropagation()
    if (onEvidence) {
      onEvidence(r, target)
    }
  }
  const s = STATUS[r.status]
  const showValue = r.status !== 'MISSING' && r.found_value != null && r.found_value !== ''
  const showReason = r.status !== 'DETECTED'

  return (
    <article data-status={r.status} data-rule={r.rule_id} className="group relative shrink-0 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-soft transition duration-200 hover:-translate-y-0.5 hover:shadow-lift dark:border-slate-800 dark:bg-slate-900">
      <span className={clsx('absolute inset-y-0 left-0 w-1', s.bar)} aria-hidden />
      <div className="py-3 pr-3 pl-4">
        <div className="flex items-start justify-between gap-2">
          <h3 className="text-sm leading-snug font-semibold">{r.title}</h3>
          <span className="shrink-0 rounded-md bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-700 dark:bg-slate-800 dark:text-slate-300">
            {r.sub_rule}
          </span>
        </div>
        {r.severity !== 'mandatory' && <p className="mt-0.5 text-[11px] font-medium text-slate-500 uppercase">{r.severity}</p>}

        {showValue && (
          <p className="mt-2 w-fit max-w-full truncate rounded-md bg-slate-100 px-2 py-1 font-mono text-xs text-slate-800 dark:bg-slate-800 dark:text-slate-200" title={formatValue(r.found_value)}>
            {formatValue(r.found_value)}
          </p>
        )}
        {showReason && <p className="mt-2 line-clamp-2 text-sm text-slate-600 dark:text-slate-400">{r.reason}</p>}
        {r.confidence != null && (
          <div className="mt-2" title="Confidence of the declaration this rule used (never above the OCR confidence)">
            <ConfidenceBar value={r.confidence} />
          </div>
        )}

        {r.other_law_note && (
          <p className="mt-2 flex gap-1.5 rounded-lg bg-sky-50 px-2 py-1.5 text-xs text-sky-900 dark:bg-sky-950/50 dark:text-sky-200">
            <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
            {r.other_law_note}
          </p>
        )}
        {r.status === 'OCR_UNCERTAIN' && (
          <p className="mt-2 flex gap-1.5 rounded-lg bg-violet-50 px-2 py-1.5 text-xs text-violet-900 dark:bg-violet-950/50 dark:text-violet-200">
            <Camera className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
            Retake this area closer, in good light
          </p>
        )}

        <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={handleEvidenceClick}
            className="inline-flex items-center gap-1 rounded-md px-1.5 py-1 text-xs font-semibold text-indigo-700 hover:bg-indigo-50 dark:text-indigo-300 dark:hover:bg-indigo-950/50"
          >
            <FileText className="h-3.5 w-3.5" aria-hidden />
            Evidence
          </button>
          <button
            type="button"
            onClick={() => setOpen((o) => !o)}
            aria-expanded={open}
            aria-controls={detailsId}
            className="inline-flex items-center gap-1 rounded-md px-1.5 py-1 text-xs font-medium text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-white"
          >
            <ChevronDown className={clsx('h-3.5 w-3.5 transition-transform', open && 'rotate-180')} aria-hidden />
            Details
          </button>
          {target && (
            <button
              type="button"
              onClick={(e) => {
                e.preventDefault()
                e.stopPropagation()
                onShow(r, target)
              }}
              className="inline-flex items-center gap-1 rounded-md px-1.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-50 dark:text-indigo-300 dark:hover:bg-indigo-950/50"
            >
              <Crosshair className="h-3.5 w-3.5" aria-hidden />
              Show on image
            </button>
          )}
          {r.unknown_facts.length > 0 && (
            <button
              type="button"
              onClick={onConfirmFacts}
              className="inline-flex items-center gap-1 rounded-md px-1.5 py-1 text-xs font-medium text-amber-800 hover:bg-amber-50 dark:text-amber-300 dark:hover:bg-amber-950/50"
            >
              <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden />
              Confirm {r.unknown_facts.map(humanize).join(', ')}
            </button>
          )}
        </div>

        <div
          id={detailsId}
          className={clsx('grid transition-[grid-template-rows] duration-200 ease-out', open ? 'grid-rows-[1fr]' : 'grid-rows-[0fr]')}
        >
          <div className="overflow-hidden">
            <div className="mt-2 flex flex-col gap-3 border-t border-slate-100 pt-3 text-sm dark:border-slate-800">
              {!showReason && <p className="text-slate-600 dark:text-slate-400">{r.reason}</p>}
              <div>
                <h4 className="text-[11px] font-semibold tracking-wide text-slate-500 uppercase">Requirement</h4>
                <p className="mt-0.5">{r.requirement}</p>
              </div>
              {r.checks.length > 0 && (
                <div>
                  <h4 className="text-[11px] font-semibold tracking-wide text-slate-500 uppercase">Checks</h4>
                  <ul className="mt-1 flex flex-col gap-1">
                    {r.checks.map((c, i) => {
                      const Icon = CHECK_ICON[String(c.passed)]
                      return (
                        <li key={i} className="flex gap-1.5 text-xs">
                          <Icon
                            className={clsx('mt-0.5 h-3.5 w-3.5 shrink-0', c.passed === true ? 'text-emerald-600' : c.passed === false ? 'text-rose-600' : 'text-slate-400')}
                            aria-label={c.passed === true ? 'passed' : c.passed === false ? 'failed' : 'skipped'}
                          />
                          <span>
                            <span className="font-medium">{humanize(c.check)}</span>{' '}
                            <span className="text-slate-500 dark:text-slate-400">{c.detail}</span>
                          </span>
                        </li>
                      )
                    })}
                  </ul>
                </div>
              )}
              {r.evidence.length > 0 && (
                <div>
                  <h4 className="text-[11px] font-semibold tracking-wide text-slate-500 uppercase">Evidence (OCR)</h4>
                  <ul className="mt-1 flex flex-col gap-1">
                    {r.evidence.map((e, i) => (
                      <li key={i} className="rounded-md bg-slate-50 px-2 py-1 font-mono text-xs break-words dark:bg-slate-800/70">
                        {e.text}
                        {e.confidence != null && <span className="text-slate-400"> · {Math.round(e.confidence * 100)}%</span>}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              <blockquote className="border-l-2 border-slate-300 pl-3 text-xs leading-relaxed text-slate-500 italic dark:border-slate-600 dark:text-slate-400">
                “{r.source_text}”
                <footer className="mt-1 not-italic">
                  Rule {r.sub_rule} · PDF page {r.source_page}
                  {r.amendment_note && <> · {r.amendment_note}</>}
                </footer>
              </blockquote>
            </div>
          </div>
        </div>
      </div>
    </article>
  )
}
