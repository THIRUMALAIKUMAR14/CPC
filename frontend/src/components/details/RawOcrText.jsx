import clsx from 'clsx'
import { ChevronDown, Copy } from 'lucide-react'
import { reportImages, useStore } from '../../state/context.js'
import { useToast } from '../common/toastContext.js'
import { QualityBadge } from '../product/FactChips.jsx'

const underline = (c) =>
  c < 0.6 ? 'underline decoration-rose-500 decoration-2 underline-offset-4' : c < 0.8 ? 'underline decoration-amber-500 decoration-2 underline-offset-4' : ''

export default function RawOcrText({ report, onShowLines }) {
  const { imageSrc } = useStore()
  const toast = useToast()
  const images = reportImages(report)

  const copyAll = async () => {
    const text = images
      .map((im) => {
        const lines = report.ocr.lines.filter((ln) => (ln.image_index ?? 0) === im.index).map((ln) => ln.text)
        return images.length > 1 ? `# ${im.side || `Photo ${im.index + 1}`} (${im.filename})\n${lines.join('\n')}` : lines.join('\n')
      })
      .join('\n\n')
    try {
      await navigator.clipboard.writeText(text)
      toast.success('Copied', `${report.ocr.lines.length} OCR lines copied to the clipboard.`)
    } catch {
      toast.error('Copy failed', 'The browser blocked clipboard access.')
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-slate-500 dark:text-slate-400">
          <span className="underline decoration-rose-500 decoration-2 underline-offset-4">below 60%</span> ·{' '}
          <span className="underline decoration-amber-500 decoration-2 underline-offset-4">60–80%</span> confidence. Click a line to see it on the photo.
        </p>
        <button
          type="button"
          onClick={copyAll}
          className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold text-slate-700 ring-1 ring-slate-200 ring-inset hover:bg-slate-50 dark:text-slate-200 dark:ring-slate-700 dark:hover:bg-slate-800"
        >
          <Copy className="h-3.5 w-3.5" aria-hidden /> Copy all text
        </button>
      </div>
      {images.map((im) => {
        const lines = report.ocr.lines.filter((ln) => (ln.image_index ?? 0) === im.index)
        return (
          <details key={im.index} open={im.index === 0} className="group rounded-xl border border-slate-200 dark:border-slate-800">
            <summary className="flex cursor-pointer list-none items-center gap-3 p-3">
              <img src={imageSrc(im.index)} alt="" className="h-11 w-11 shrink-0 rounded-lg object-cover ring-1 ring-slate-200 dark:ring-slate-700" />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-semibold">{im.side || `Photo ${im.index + 1}`}</p>
                <p className="truncate text-xs text-slate-500 dark:text-slate-400">
                  {im.filename} · {lines.length} lines
                </p>
              </div>
              <QualityBadge image={im} />
              <ChevronDown className="h-4 w-4 shrink-0 text-slate-500 transition-transform group-open:rotate-180" aria-hidden />
            </summary>
            {lines.length ? (
              <ol className="scroll-thin max-h-96 overflow-y-auto border-t border-slate-100 p-2 dark:border-slate-800">
                {lines.map((ln) => (
                  <li key={ln.index}>
                    <button
                      type="button"
                      onClick={() => onShowLines([ln.index], `OCR line “${ln.text}”`)}
                      className="flex w-full items-baseline gap-3 rounded-lg px-2 py-1.5 text-left hover:bg-slate-50 dark:hover:bg-slate-800/60"
                    >
                      <span className="w-10 shrink-0 text-right text-[11px] tabular-nums text-slate-400">{Math.round(ln.confidence * 100)}%</span>
                      <span className={clsx('font-mono text-xs break-words', underline(ln.confidence))}>{ln.text}</span>
                    </button>
                  </li>
                ))}
              </ol>
            ) : (
              <p className="border-t border-slate-100 p-4 text-sm text-slate-500 dark:border-slate-800">No text recognised on this photo.</p>
            )}
          </details>
        )
      })}
    </div>
  )
}
