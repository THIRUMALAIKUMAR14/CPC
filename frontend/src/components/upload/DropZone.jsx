import clsx from 'clsx'
import { Upload } from 'lucide-react'
import { useRef, useState } from 'react'

export default function DropZone({ onFiles, disabled, compact }) {
  const input = useRef(null)
  const [over, setOver] = useState(false)
  const open = () => !disabled && input.current?.click()
  return (
    <div
      role="button"
      tabIndex={disabled ? -1 : 0}
      aria-disabled={disabled}
      aria-label="Add packet photos"
      onClick={open}
      onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), open())}
      onDragOver={(e) => {
        e.preventDefault()
        if (!disabled) setOver(true)
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault()
        setOver(false)
        if (!disabled) onFiles([...(e.dataTransfer.files || [])])
      }}
      className={clsx(
        'group flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed text-center transition',
        compact ? 'gap-2 px-4 py-6' : 'gap-3 px-6 py-12 sm:py-14',
        over
          ? 'border-indigo-500 bg-indigo-50/80 dark:bg-indigo-950/40'
          : 'border-slate-300 bg-slate-50/60 hover:border-indigo-400 hover:bg-indigo-50/40 dark:border-slate-700 dark:bg-slate-900/40 dark:hover:border-indigo-500 dark:hover:bg-indigo-950/20',
        disabled && 'pointer-events-none opacity-50',
      )}
    >
      <span
        className={clsx(
          'flex items-center justify-center rounded-2xl bg-white text-indigo-600 shadow-soft ring-1 ring-slate-200 transition group-hover:scale-105 dark:bg-slate-800 dark:text-indigo-400 dark:ring-slate-700',
          compact ? 'h-10 w-10' : 'h-14 w-14',
        )}
      >
        <Upload className={compact ? 'h-5 w-5' : 'h-6 w-6'} aria-hidden />
      </span>
      <div>
        <p className={clsx('font-semibold', compact ? 'text-sm' : 'text-base')}>
          Drop packet photos here or <span className="text-indigo-600 dark:text-indigo-400">click to browse</span>
        </p>
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">JPG, PNG or WebP · up to 6 photos · max 10 MB each</p>
      </div>
      <input
        ref={input}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        multiple
        className="hidden"
        onChange={(e) => {
          onFiles([...(e.target.files || [])])
          e.target.value = ''
        }}
      />
    </div>
  )
}
