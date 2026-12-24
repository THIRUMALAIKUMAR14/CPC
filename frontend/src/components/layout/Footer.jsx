import { Info } from 'lucide-react'

export default function Footer({ report, health }) {
  const disclaimer =
    report?.disclaimer ||
    'Preliminary label-declaration screening only. Not a legal determination. Confirm findings on the physical label.'
  const version = report?.rules_version || health?.rules_version
  const when = report ? new Date(report.updated_at).toLocaleString() : null
  return (
    <footer className="mx-auto mt-10 w-full max-w-[1600px] px-4 pb-10 sm:px-6">
      <div className="flex gap-3 rounded-2xl border border-sky-200/70 bg-sky-50/70 p-4 text-sm text-sky-950 dark:border-sky-900/60 dark:bg-sky-950/30 dark:text-sky-100">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-sky-600 dark:text-sky-400" aria-hidden />
        <div>
          <p>{disclaimer}</p>
          <p className="mt-1 text-xs text-sky-800/80 dark:text-sky-200/70">
            {version && <>Rules reference {version}</>}
            {when && <> · analysed {when}</>}
            {report && <> · revision {report.revision}</>}
          </p>
        </div>
      </div>
    </footer>
  )
}
