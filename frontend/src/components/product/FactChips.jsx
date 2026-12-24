import clsx from 'clsx'
import { CheckCircle2, AlertTriangle } from 'lucide-react'
import { humanize, pct } from '../../lib/format.js'
import { useStore } from '../../state/context.js'

function Chip({ label, value, muted }) {
  return (
    <span className="inline-flex max-w-full items-baseline gap-1.5 rounded-lg bg-slate-100 px-2.5 py-1 text-xs dark:bg-slate-800">
      <span className="shrink-0 text-slate-500 dark:text-slate-400">{label}</span>
      <span className={clsx('truncate font-semibold', muted ? 'text-slate-400 dark:text-slate-500' : 'text-slate-800 dark:text-slate-100')}>
        {value}
      </span>
    </span>
  )
}

export function QualityBadge({ image }) {
  const q = image.quality
  const good = q.quality === 'good'
  const Icon = good ? CheckCircle2 : AlertTriangle
  const tip = `Blur score ${q.blur_score} · mean OCR confidence ${pct(q.mean_ocr_confidence)}${q.issues.length ? ` · ${q.issues.join(', ')}` : ''}`
  return (
    <span
      title={tip}
      className={clsx(
        'inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ring-inset',
        good
          ? 'bg-emerald-50 text-emerald-700 ring-emerald-600/20 dark:bg-emerald-950/50 dark:text-emerald-300'
          : 'bg-amber-50 text-amber-800 ring-amber-600/25 dark:bg-amber-950/50 dark:text-amber-300',
      )}
    >
      <Icon className="h-3 w-3" aria-hidden />
      {image.side || `Photo ${image.index + 1}`}: {good ? 'Good' : 'Low'}
      <span className="sr-only"> ({tip})</span>
    </span>
  )
}

export default function FactChips({ report, images }) {
  const { dispatch } = useStore()
  const f = report.facts.facts
  const nq = report.packet.fields.net_quantity
  const mrp = report.packet.fields.mrp
  const unknown = (v) => v === 'unknown' || v === undefined || v === null

  const locate = (field, label) => {
    if (!field) return
    let indices = field.line_indices?.length ? field.line_indices : []
    if (!indices.length && field.value) {
      const val = String(field.value).toLowerCase().trim()
      const m = (report?.ocr?.lines || []).find(
        (ln) => ln.text.toLowerCase().includes(val) || val.includes(ln.text.toLowerCase()),
      )
      if (m) indices = [m.index]
    }
    if (indices.length) {
      const ln = report?.ocr?.lines?.find((l) => l.index === indices[0])
      dispatch({
        type: 'show',
        imageIndex: ln?.image_index ?? 0,
        highlight: { lineIndices: indices, boxes: [], status: null, label: `${label}: ${field.value}` },
      })
      document.getElementById('ocr-detection')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap gap-1.5">
        <Chip label="Category" value={unknown(f.commodity_category) ? 'not identified' : humanize(f.commodity_category)} muted={unknown(f.commodity_category)} />
        <Chip label="Package" value={humanize(f.package_type)} />
        <Chip label="Imported" value={unknown(f.is_imported) ? 'unknown' : f.is_imported ? 'yes' : 'no'} muted={unknown(f.is_imported)} />
        {nq?.value && nq.value !== 'not found' && (
          <button
            type="button"
            onClick={() => locate(nq, 'Net quantity')}
            className="cursor-pointer transition hover:opacity-85 text-left"
            title="Click to view Net quantity on original packet image"
          >
            <Chip label="Net qty" value={nq.value} />
          </button>
        )}
        {mrp?.value && mrp.value !== 'not found' && (
          <button
            type="button"
            onClick={() => locate(mrp, 'MRP')}
            className="cursor-pointer transition hover:opacity-85 text-left"
            title="Click to view MRP on original packet image"
          >
            <Chip label="MRP" value={mrp.value} />
          </button>
        )}
      </div>
      <div className="flex flex-wrap gap-1.5" aria-label="Image quality">
        {images.map((im) => (
          <QualityBadge key={im.index} image={im} />
        ))}
      </div>
    </div>
  )
}
