import clsx from 'clsx'
import { ImageOff } from 'lucide-react'
import { useState } from 'react'
import { highlightBoxes } from '../../lib/evidence.js'
import { STATUS } from '../../lib/status.js'

/**
 * A photo with an SVG overlay in the photo's own pixel space (viewBox = natural size), so boxes scale
 * with whatever size the image is displayed at.
 */
export default function ImageViewer({ src, alt, width, height, lines = [], imageIndex = 0, highlight, showAllBoxes, className, imgClassName }) {
  const [failed, setFailed] = useState(false)
  const boxes = highlightBoxes(highlight, imageIndex, lines)
  const colour = STATUS[highlight?.status]?.hex ?? '#6366f1'
  const sw = Math.max(width, height) / 300
  if (!src || failed) {
    return (
      <div className={clsx('flex aspect-square flex-col gap-2 items-center justify-center p-4 text-center rounded-xl bg-slate-100 text-slate-400 dark:bg-slate-800', className)}>
        <ImageOff className="h-8 w-8 text-slate-400" aria-label="Image unavailable" />
        <span className="text-xs font-medium text-slate-500 dark:text-slate-400">
          Original scan images are no longer available.
        </span>
      </div>
    )
  }
  return (
    <div className={clsx('relative', className)}>
      <img src={src} alt={alt} onError={() => setFailed(true)} className={clsx('block h-auto w-full', imgClassName)} draggable={false} />
      <svg
        className="pointer-events-none absolute inset-0 h-full w-full"
        viewBox={`0 0 ${width} ${height}`}
        preserveAspectRatio="none"
        aria-hidden
      >
        {showAllBoxes &&
          lines
            .filter((ln) => (ln.image_index ?? 0) === imageIndex)
            .map((ln) => (
              <rect
                key={ln.index}
                x={ln.bbox[0]}
                y={ln.bbox[1]}
                width={ln.bbox[2] - ln.bbox[0]}
                height={ln.bbox[3] - ln.bbox[1]}
                fill="none"
                stroke={ln.confidence < 0.8 ? '#e11d48' : '#6366f1'}
                strokeOpacity="0.5"
                strokeWidth={sw * 0.6}
              />
            ))}
        {boxes.map(([x0, y0, x1, y1], i) => {
          const pad = sw * 2
          return (
            <g key={i}>
              <rect
                x={x0 - pad}
                y={y0 - pad}
                width={x1 - x0 + pad * 2}
                height={y1 - y0 + pad * 2}
                rx={sw * 2}
                fill={colour}
                fillOpacity="0.16"
                stroke={colour}
                strokeWidth={sw * 1.6}
              >
                <animate attributeName="stroke-opacity" values="1;0.35;1" dur="1.6s" repeatCount="indefinite" />
              </rect>
            </g>
          )
        })}
      </svg>
    </div>
  )
}
