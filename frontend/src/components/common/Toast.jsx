import clsx from 'clsx'
import { AlertTriangle, CheckCircle2, Info, X } from 'lucide-react'
import { useCallback, useMemo, useRef, useState } from 'react'
import { ToastContext } from './toastContext.js'

const ICONS = { error: AlertTriangle, success: CheckCircle2, info: Info }
const STYLES = {
  error: 'border-rose-200 bg-white text-rose-900 dark:border-rose-900 dark:bg-slate-900 dark:text-rose-100',
  success: 'border-emerald-200 bg-white text-emerald-900 dark:border-emerald-900 dark:bg-slate-900 dark:text-emerald-100',
  info: 'border-sky-200 bg-white text-sky-900 dark:border-sky-900 dark:bg-slate-900 dark:text-sky-100',
}
const ICON_COLOUR = { error: 'text-rose-500', success: 'text-emerald-500', info: 'text-sky-500' }

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const seq = useRef(0)
  const dismiss = useCallback((id) => setToasts((t) => t.filter((x) => x.id !== id)), [])
  const push = useCallback(
    (kind, title, text) => {
      const id = ++seq.current
      setToasts((t) => [...t.filter((x) => x.title !== title), { id, kind, title, text }].slice(-4))
      setTimeout(() => dismiss(id), kind === 'error' ? 7000 : 4000)
    },
    [dismiss],
  )
  const api = useMemo(
    () => ({
      error: (title, text) => push('error', title, text),
      success: (title, text) => push('success', title, text),
      info: (title, text) => push('info', title, text),
    }),
    [push],
  )
  return (
    <ToastContext.Provider value={api}>
      {children}
      <div
        aria-live="polite"
        className="pointer-events-none fixed inset-x-0 bottom-4 z-50 flex flex-col items-center gap-2 px-4 sm:items-end sm:pr-6"
      >
        {toasts.map((t) => {
          const Icon = ICONS[t.kind]
          return (
            <div
              key={t.id}
              role={t.kind === 'error' ? 'alert' : 'status'}
              className={clsx(
                'animate-toast-in pointer-events-auto flex w-full max-w-sm items-start gap-3 rounded-xl border p-3.5 shadow-lift',
                STYLES[t.kind],
              )}
            >
              <Icon className={clsx('mt-0.5 h-5 w-5 shrink-0', ICON_COLOUR[t.kind])} aria-hidden />
              <div className="min-w-0 flex-1 text-sm">
                <p className="font-semibold">{t.title}</p>
                {t.text && <p className="mt-0.5 text-slate-600 dark:text-slate-300">{t.text}</p>}
              </div>
              <button
                type="button"
                onClick={() => dismiss(t.id)}
                className="rounded-md p-0.5 text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
                aria-label="Dismiss"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          )
        })}
      </div>
    </ToastContext.Provider>
  )
}
