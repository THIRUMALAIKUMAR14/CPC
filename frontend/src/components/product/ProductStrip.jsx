import clsx from 'clsx'
import { Crosshair, Maximize2, RefreshCw, SlidersHorizontal, X } from 'lucide-react'
import { useState } from 'react'
import { reportImages, useStore } from '../../state/context.js'
import ComplianceScore from './ComplianceScore.jsx'
import FactChips from './FactChips.jsx'
import ConfidenceGauge from './ConfidenceGauge.jsx'
import HeadlineBanner from './HeadlineBanner.jsx'
import ImageViewer from './ImageViewer.jsx'
import Lightbox from './Lightbox.jsx'
import StatusBar from './StatusBar.jsx'

export default function ProductStrip({ report, onEdit, onRescan }) {
  const { state, dispatch, imageSrc } = useStore()
  const [lightbox, setLightbox] = useState(false)
  const images = reportImages(report)
  const { imageIndex, highlight } = state.viewer
  const current = images[Math.min(imageIndex, images.length - 1)]
  const name = report.packet.fields.product_name?.value
  const generic = report.packet.fields.generic_name?.value
  const show = (i) => dispatch({ type: 'show', imageIndex: i, highlight })

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-soft dark:border-slate-800 dark:bg-slate-900">
      <div className="grid gap-6 lg:grid-cols-[auto_minmax(0,1fr)_minmax(0,22rem)]">
        {/* LEFT: product photos */}
        <div className="flex flex-col items-center gap-3 sm:flex-row sm:items-start lg:flex-col">
          <button
            type="button"
            onClick={() => setLightbox(true)}
            className="group relative w-full max-w-[220px] overflow-hidden rounded-xl bg-slate-100 ring-1 ring-slate-200 transition hover:shadow-lift sm:w-[180px] dark:bg-slate-800 dark:ring-slate-700"
            aria-label="Open photo viewer"
          >
            <ImageViewer
              src={imageSrc(current.index)}
              alt={`${current.side || 'Primary'} photo of the packet`}
              width={current.width}
              height={current.height}
              lines={report.ocr.lines}
              imageIndex={current.index}
              highlight={highlight}
            />
            <span className="absolute right-2 bottom-2 inline-flex items-center gap-1 rounded-md bg-slate-900/70 px-1.5 py-1 text-[11px] font-medium text-white opacity-0 transition group-hover:opacity-100">
              <Maximize2 className="h-3 w-3" aria-hidden /> Zoom
            </span>
          </button>
          {images.length > 1 && (
            <ul className="flex flex-wrap gap-2 sm:max-w-[180px]" aria-label="All photos">
              {images.map((im) => (
                <li key={im.index}>
                  <button
                    type="button"
                    onClick={() => show(im.index)}
                    aria-label={`Show ${im.side || `photo ${im.index + 1}`}`}
                    aria-pressed={im.index === current.index}
                    className={clsx(
                      'block h-12 w-12 overflow-hidden rounded-lg ring-2 transition',
                      im.index === current.index ? 'ring-indigo-500' : 'ring-transparent opacity-70 hover:opacity-100',
                    )}
                  >
                    <img src={imageSrc(im.index)} alt="" className="h-full w-full object-cover" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* MIDDLE: product details */}
        <div className="flex min-w-0 flex-col gap-4">
          <div>
            <p className="text-xs font-semibold tracking-wide text-slate-500 uppercase dark:text-slate-400">
              {current.side ? `${current.side} photo` : 'Product'} · {images.length} photo{images.length > 1 ? 's' : ''}
            </p>
            <h1 className={clsx('mt-1 text-2xl font-semibold tracking-tight break-words', !name && 'text-slate-400 dark:text-slate-500')}>
              {name || 'Product name not detected'}
            </h1>
            {generic && <p className="mt-0.5 text-sm text-slate-600 dark:text-slate-400">{generic}</p>}
          </div>
          <FactChips report={report} images={images} />
          {highlight && (
            <div className="inline-flex w-fit items-center gap-2 rounded-lg bg-indigo-50 px-2.5 py-1.5 text-xs font-medium text-indigo-800 dark:bg-indigo-950/50 dark:text-indigo-200">
              <Crosshair className="h-3.5 w-3.5" aria-hidden />
              Showing: {highlight.label}
              <button
                type="button"
                onClick={() => dispatch({ type: 'show', imageIndex: current.index, highlight: null })}
                className="rounded p-0.5 hover:bg-indigo-100 dark:hover:bg-indigo-900"
                aria-label="Clear highlight"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          )}
          <ComplianceScore counts={report.summary.counts} />
        </div>

        {/* RIGHT: verdict */}
        <div className="flex flex-col gap-4">
          <HeadlineBanner report={report} />
          <ConfidenceGauge confidence={report.summary.confidence} />
          <StatusBar counts={report.summary.counts} />
          <button
            type="button"
            onClick={onEdit}
            className="inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold text-slate-700 ring-1 ring-slate-200 transition ring-inset hover:bg-slate-50 dark:text-slate-200 dark:ring-slate-700 dark:hover:bg-slate-800"
          >
            <SlidersHorizontal className="h-4 w-4" aria-hidden /> Edit packet details
          </button>
          {onRescan && (
            <button
              type="button"
              onClick={onRescan}
              className="inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold text-slate-700 ring-1 ring-slate-200 transition ring-inset hover:bg-slate-50 dark:text-slate-200 dark:ring-slate-700 dark:hover:bg-slate-800"
            >
              <RefreshCw className="h-4 w-4" aria-hidden /> Retake / Rescan
            </button>
          )}
        </div>
      </div>
      <Lightbox
        open={lightbox}
        onClose={() => setLightbox(false)}
        images={images}
        index={current.index}
        onIndex={show}
        srcFor={imageSrc}
        lines={report.ocr.lines}
        highlight={highlight}
      />
    </section>
  )
}
