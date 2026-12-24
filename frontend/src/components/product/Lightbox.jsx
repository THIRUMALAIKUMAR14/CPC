import clsx from 'clsx'
import { ChevronLeft, ChevronRight, X, ZoomIn, ZoomOut } from 'lucide-react'
import { useEffect, useState } from 'react'
import ImageViewer from './ImageViewer.jsx'

export default function Lightbox({ open, onClose, images, index, onIndex, srcFor, lines, highlight }) {
  const [zoom, setZoom] = useState(1)
  const count = images.length
  const go = (d) => {
    onIndex((index + d + count) % count)
    setZoom(1)
  }
  useEffect(() => {
    if (!open) return undefined
    const onKey = (e) => {
      if (e.key === 'Escape') onClose()
      else if (e.key === 'ArrowRight' && count > 1) go(1)
      else if (e.key === 'ArrowLeft' && count > 1) go(-1)
      else if (e.key === '+' || e.key === '=') setZoom((z) => Math.min(4, z + 0.5))
      else if (e.key === '-') setZoom((z) => Math.max(1, z - 0.5))
    }
    document.addEventListener('keydown', onKey)
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = prev
    }
  })
  if (!open) return null
  const img = images[index]
  const ctl = 'inline-flex h-10 w-10 items-center justify-center rounded-full bg-white/10 text-white backdrop-blur hover:bg-white/20 disabled:opacity-40'
  return (
    <div className="animate-fade-in fixed inset-0 z-50 flex flex-col bg-slate-950/95" role="dialog" aria-modal="true" aria-label="Photo viewer">
      <div className="flex items-center justify-between gap-3 px-4 py-3 text-white">
        <p className="truncate text-sm">
          <span className="font-semibold">{img.side || `Photo ${index + 1}`}</span>
          <span className="text-white/60"> · {img.filename} · {index + 1}/{count}</span>
        </p>
        <div className="flex items-center gap-2">
          <button type="button" className={ctl} onClick={() => setZoom((z) => Math.max(1, z - 0.5))} disabled={zoom <= 1} aria-label="Zoom out">
            <ZoomOut className="h-5 w-5" />
          </button>
          <span className="w-12 text-center text-sm tabular-nums">{Math.round(zoom * 100)}%</span>
          <button type="button" className={ctl} onClick={() => setZoom((z) => Math.min(4, z + 0.5))} disabled={zoom >= 4} aria-label="Zoom in">
            <ZoomIn className="h-5 w-5" />
          </button>
          <button type="button" className={ctl} onClick={onClose} aria-label="Close viewer">
            <X className="h-5 w-5" />
          </button>
        </div>
      </div>
      <div className="relative flex min-h-0 flex-1 items-center justify-center">
        {count > 1 && (
          <button type="button" className={clsx(ctl, 'absolute left-3 z-10')} onClick={() => go(-1)} aria-label="Previous photo">
            <ChevronLeft className="h-6 w-6" />
          </button>
        )}
        <div className="scroll-thin h-full w-full overflow-auto">
          <div className="flex min-h-full items-center justify-center p-4">
            {/* width follows the aspect ratio so the photo fits the screen at 100% and the overlay stays aligned */}
            <div className="shrink-0" style={{ width: `calc(${zoom} * min(100%, calc((100vh - 9rem) * ${img.width / img.height})))` }}>
              <ImageViewer
                src={srcFor(index)}
                alt={`${img.side || 'Packet'} photo`}
                width={img.width}
                height={img.height}
                lines={lines}
                imageIndex={index}
                highlight={highlight}
                imgClassName="rounded-lg"
              />
            </div>
          </div>
        </div>
        {count > 1 && (
          <button type="button" className={clsx(ctl, 'absolute right-3 z-10')} onClick={() => go(1)} aria-label="Next photo">
            <ChevronRight className="h-6 w-6" />
          </button>
        )}
      </div>
    </div>
  )
}
