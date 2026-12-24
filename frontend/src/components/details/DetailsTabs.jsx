import clsx from 'clsx'
import { useState } from 'react'
import BatchLotCard from './BatchLotCard.jsx'
import ExtractedInfo from './ExtractedInfo.jsx'
import RawOcrText from './RawOcrText.jsx'

const TABS = [
  ['extracted', 'Extracted information'],
  ['batch', 'Batch / Lot info'],
  ['ocr', 'Raw OCR text'],
]

export default function DetailsTabs({ report, onShowLines }) {
  const [tab, setTab] = useState('extracted')
  return (
    <section className="rounded-2xl border border-slate-200 bg-white shadow-soft dark:border-slate-800 dark:bg-slate-900">
      <div role="tablist" aria-label="Details" className="flex gap-1 border-b border-slate-200 px-3 pt-2 dark:border-slate-800">
        {TABS.map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`tab-${id}`}
            aria-selected={tab === id}
            aria-controls={`tabpanel-${id}`}
            onClick={() => setTab(id)}
            className={clsx(
              '-mb-px border-b-2 px-3 py-2.5 text-sm font-semibold transition',
              tab === id
                ? 'border-indigo-600 text-indigo-700 dark:border-indigo-400 dark:text-indigo-300'
                : 'border-transparent text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200',
            )}
          >
            {label}
          </button>
        ))}
      </div>
      <div id={`tabpanel-${tab}`} role="tabpanel" aria-labelledby={`tab-${tab}`} className="p-5">
        {tab === 'extracted' ? (
          <ExtractedInfo report={report} onShowLines={onShowLines} />
        ) : tab === 'batch' ? (
          <BatchLotCard report={report} onShowLines={onShowLines} />
        ) : (
          <RawOcrText report={report} onShowLines={onShowLines} />
        )}
      </div>
    </section>
  )
}
