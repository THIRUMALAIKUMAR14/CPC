import clsx from 'clsx'
import { Search } from 'lucide-react'

const FILTERS = [
  ['all', 'All'],
  ['mandatory', 'Mandatory only'],
  ['visual', 'Visual & manual checks'],
]

export default function ResultsToolbar({ query, onQuery, filter, onFilter }) {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <label className="relative block w-full sm:max-w-sm">
        <span className="sr-only">Search rules</span>
        <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden />
        <input
          type="search"
          value={query}
          onChange={(e) => onQuery(e.target.value)}
          placeholder="Search rules, values or findings…"
          className="w-full rounded-xl border border-slate-200 bg-white py-2 pr-3 pl-9 text-sm shadow-soft dark:border-slate-800 dark:bg-slate-900"
        />
      </label>
      <div role="radiogroup" aria-label="Filter rules" className="no-scrollbar flex gap-1.5 overflow-x-auto">
        {FILTERS.map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="radio"
            aria-checked={filter === id}
            onClick={() => onFilter(id)}
            className={clsx(
              'shrink-0 rounded-full px-3 py-1.5 text-xs font-semibold whitespace-nowrap transition',
              filter === id
                ? 'bg-slate-900 text-white dark:bg-white dark:text-slate-900'
                : 'bg-white text-slate-600 ring-1 ring-slate-200 ring-inset hover:bg-slate-50 dark:bg-slate-900 dark:text-slate-300 dark:ring-slate-700 dark:hover:bg-slate-800',
            )}
          >
            {label}
          </button>
        ))}
      </div>
    </div>
  )
}
