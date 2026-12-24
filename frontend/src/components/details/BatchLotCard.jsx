import clsx from 'clsx'
import { AlertTriangle, Calendar, CheckCircle2, Clock, Hash, Layers, Package } from 'lucide-react'

export default function BatchLotCard({ report }) {
  const batch = report?.batch || report?.packet?.batch

  if (!batch) {
    return (
      <div className="rounded-xl border border-slate-200/80 bg-slate-50/50 p-6 text-center text-sm text-slate-500 dark:border-slate-800 dark:bg-slate-800/30 dark:text-slate-400">
        <Package className="mx-auto h-8 w-8 text-slate-400 mb-2 opacity-60" aria-hidden />
        No batch or lot declarations were detected on the uploaded photos.
      </div>
    )
  }

  // Only include items that are ACTUALLY detected (truthy, non-empty)
  const items = []

  if (batch.batch_number) {
    items.push({
      key: 'batch_number',
      label: 'Batch / Lot No.',
      value: batch.batch_number,
      icon: Hash,
    })
  }

  if (batch.lot_number && batch.lot_number !== batch.batch_number) {
    items.push({
      key: 'lot_number',
      label: 'Lot No.',
      value: batch.lot_number,
      icon: Hash,
    })
  }

  if (batch.manufacture_date) {
    items.push({
      key: 'manufacture_date',
      label: 'Manufacture Date',
      value: batch.manufacture_date,
      icon: Calendar,
    })
  }

  if (batch.packing_date) {
    items.push({
      key: 'packing_date',
      label: 'Packing Date',
      value: batch.packing_date,
      icon: Calendar,
    })
  }

  if (batch.best_before) {
    items.push({
      key: 'best_before',
      label: 'Best Before',
      value: batch.best_before,
      icon: Clock,
    })
  }

  if (batch.expiry_date) {
    items.push({
      key: 'expiry_date',
      label: 'Expiry Date',
      value: batch.expiry_date,
      icon: Clock,
    })
  } else if (batch.use_by) {
    items.push({
      key: 'use_by',
      label: 'Use By',
      value: batch.use_by,
      icon: Clock,
    })
  }

  if (items.length === 0) {
    return (
      <div className="rounded-xl border border-slate-200/80 bg-slate-50/50 p-6 text-center text-sm text-slate-500 dark:border-slate-800 dark:bg-slate-800/30 dark:text-slate-400">
        <Package className="mx-auto h-8 w-8 text-slate-400 mb-2 opacity-60" aria-hidden />
        No batch or lot declarations were detected on the uploaded photos.
      </div>
    )
  }

  return (
    <div className="space-y-4">
      {/* Date Relationship Validation Banner if present */}
      {batch.date_relationship_status && (
        <div
          className={clsx(
            'flex items-center gap-2.5 rounded-xl p-3.5 text-xs font-medium ring-1 ring-inset',
            batch.date_relationship_status === 'VALID'
              ? 'bg-emerald-50 text-emerald-800 ring-emerald-600/20 dark:bg-emerald-950/40 dark:text-emerald-300 dark:ring-emerald-500/30'
              : 'bg-amber-50 text-amber-800 ring-amber-600/20 dark:bg-amber-950/40 dark:text-amber-300 dark:ring-amber-500/30',
          )}
        >
          {batch.date_relationship_status === 'VALID' ? (
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" aria-hidden />
          ) : (
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400" aria-hidden />
          )}
          <span>
            {batch.date_relationship_status === 'VALID'
              ? '✓ Date relationship appears valid'
              : `⚠ REVIEW REQUIRED: ${batch.date_relationship_reason || 'Date verification needed'}`}
          </span>
        </div>
      )}

      {/* Grid of detected batch / production items */}
      <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {items.map((item) => {
          const Icon = item.icon
          return (
            <div
              key={item.key}
              className="flex items-start gap-3 rounded-xl border border-slate-200/80 bg-slate-50/60 p-3.5 transition dark:border-slate-800 dark:bg-slate-800/40"
            >
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-500/10 text-indigo-600 ring-1 ring-indigo-500/20 dark:text-indigo-400">
                <Icon className="h-4 w-4" aria-hidden />
              </div>
              <div className="min-w-0 flex-1">
                <dt className="text-xs font-medium text-slate-500 dark:text-slate-400">{item.label}</dt>
                <dd className="mt-0.5 text-sm font-bold tracking-tight text-slate-900 break-words dark:text-white">
                  {item.value}
                </dd>
              </div>
            </div>
          )
        })}
      </dl>

      {/* Source Images badge */}
      {batch.source_images && batch.source_images.length > 0 && (
        <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400 pt-1">
          <Layers className="h-3.5 w-3.5" aria-hidden />
          <span>Extracted across: {batch.source_images.join(', ')}</span>
        </div>
      )}
    </div>
  )
}
