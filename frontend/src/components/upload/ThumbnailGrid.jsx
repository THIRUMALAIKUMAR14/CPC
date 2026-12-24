import clsx from 'clsx'
import { Star, X } from 'lucide-react'
import { SIDES, formatBytes } from '../../lib/format.js'

export default function ThumbnailGrid({ images, primaryId, onRemove, onSide, onPrimary, disabled }) {
  return (
    <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
      {images.map((im, i) => {
        const primary = im.id === primaryId
        return (
          <li key={im.id} className="group flex flex-col gap-2">
            <div
              className={clsx(
                'relative aspect-square overflow-hidden rounded-xl bg-slate-100 ring-1 transition dark:bg-slate-800',
                primary ? 'ring-2 ring-indigo-500' : 'ring-slate-200 dark:ring-slate-700',
              )}
            >
              <img src={im.url} alt={`Packet photo ${i + 1}: ${im.side}`} className="h-full w-full object-cover" />
              <button
                type="button"
                disabled={disabled}
                onClick={() => onPrimary(im.id)}
                aria-pressed={primary}
                aria-label={primary ? 'Primary photo' : 'Make this the primary photo'}
                title={primary ? 'Primary photo' : 'Make primary'}
                className={clsx(
                  'absolute top-2 left-2 inline-flex items-center gap-1 rounded-full px-2 py-1 text-[11px] font-semibold shadow-soft transition',
                  primary
                    ? 'bg-indigo-600 text-white'
                    : 'bg-white/90 text-slate-700 opacity-0 group-hover:opacity-100 focus-visible:opacity-100 dark:bg-slate-900/90 dark:text-slate-200',
                )}
              >
                <Star className={clsx('h-3.5 w-3.5', primary && 'fill-current')} aria-hidden />
                {primary ? 'Primary' : 'Set primary'}
              </button>
              <button
                type="button"
                disabled={disabled}
                onClick={() => onRemove(im.id)}
                aria-label={`Remove ${im.name}`}
                className="absolute top-2 right-2 inline-flex h-7 w-7 items-center justify-center rounded-full bg-slate-900/70 text-white opacity-0 shadow-soft transition group-hover:opacity-100 hover:bg-rose-600 focus-visible:opacity-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <select
              value={im.side}
              disabled={disabled}
              onChange={(e) => onSide(im.id, e.target.value)}
              aria-label={`Side of ${im.name}`}
              className="w-full rounded-lg border border-slate-200 bg-white px-2 py-1 text-xs font-medium dark:border-slate-700 dark:bg-slate-800"
            >
              {SIDES.map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
            <div className="min-w-0 text-xs leading-tight">
              <p className="truncate font-medium" title={im.name}>
                {im.name}
              </p>
              <p className="text-slate-500 dark:text-slate-400">{formatBytes(im.size)}</p>
            </div>
          </li>
        )
      })}
    </ul>
  )
}
