import clsx from 'clsx'
import {
  BookOpen,
  FileDown,
  History,
  LogOut,
  PackageSearch,
  RefreshCw,
  RotateCcw,
  Shield,
  User,
} from 'lucide-react'
import ThemeToggle from './ThemeToggle.jsx'

const btn =
  'inline-flex h-9 items-center gap-2 rounded-lg px-3 text-sm font-medium transition focus-visible:outline-2 focus-visible:outline-indigo-500'

export default function TopBar({
  health,
  healthError,
  onRules,
  pdfHref,
  onNewScan,
  onHistory,
  onRescan,
  user,
  onLogout,
}) {
  const ocr = healthError
    ? { cls: 'bg-rose-500', text: 'Backend offline' }
    : !health
      ? { cls: 'bg-slate-400', text: 'Connecting…' }
      : health.ocr_ready
        ? { cls: 'bg-emerald-500', text: 'OCR ready' }
        : health.ocr_error
          ? { cls: 'bg-rose-500', text: 'OCR failed' }
          : { cls: 'animate-pulse bg-amber-500', text: 'OCR loading…' }

  const getRoleBadge = (role) => {
    switch (role) {
      case 'admin':
        return { label: 'Admin', cls: 'bg-purple-100 text-purple-800 dark:bg-purple-950/60 dark:text-purple-300 ring-purple-200 dark:ring-purple-900' }
      case 'officer':
        return { label: 'Legal Metrology Officer', cls: 'bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300 ring-amber-200 dark:ring-amber-900' }
      case 'manufacturer':
        return { label: 'Manufacturer / Importer', cls: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300 ring-emerald-200 dark:ring-emerald-900' }
      case 'retailer':
        return { label: 'Retailer', cls: 'bg-sky-100 text-sky-800 dark:bg-sky-950/60 dark:text-sky-300 ring-sky-200 dark:ring-sky-900' }
      default:
        return { label: role || 'User', cls: 'bg-slate-100 text-slate-800 dark:bg-slate-800 dark:text-slate-300 ring-slate-200 dark:ring-slate-700' }
    }
  }

  const roleBadge = user ? getRoleBadge(user.role) : null

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/85 backdrop-blur-md dark:border-slate-800 dark:bg-slate-950/80">
      <div className="mx-auto flex max-w-[1600px] items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <div className="flex min-w-0 items-center gap-3">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 text-white shadow-soft">
            <PackageSearch className="h-5 w-5" aria-hidden />
          </span>
          <div className="min-w-0">
            <p className="truncate text-[15px] font-semibold tracking-tight text-slate-900 dark:text-white">
              Legal Metrology Compliance
            </p>
            <p className="hidden truncate text-xs text-slate-500 sm:block dark:text-slate-400">
              Packaged Commodities Rules, 2011 · Preliminary Screening
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {/* OCR status */}
          <span
            className="hidden items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium text-slate-600 ring-1 ring-slate-200 ring-inset lg:inline-flex dark:text-slate-300 dark:ring-slate-700"
            title={health ? `Rules ${health.rules_version} · ${health.rules_count} rules · LLM ${health.llm_enabled ? 'on' : 'off'}` : healthError || ''}
          >
            <span className={clsx('h-2 w-2 rounded-full', ocr.cls)} aria-hidden />
            {ocr.text}
          </span>

          {/* Rules Reference */}
          <button
            type="button"
            onClick={onRules}
            className={clsx(btn, 'text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800')}
          >
            <BookOpen className="h-4 w-4" aria-hidden />
            <span className="hidden md:inline">Rules</span>
          </button>

          {/* PDF Download if active report */}
          {pdfHref && (
            <a
              href={pdfHref}
              className={clsx(btn, 'text-slate-700 ring-1 ring-slate-200 ring-inset hover:bg-slate-100 dark:text-slate-200 dark:ring-slate-700 dark:hover:bg-slate-800')}
            >
              <FileDown className="h-4 w-4" aria-hidden />
              <span className="hidden md:inline">PDF</span>
            </a>
          )}

          {/* Rescan / New Scan */}
          {onRescan && (
            <button
              type="button"
              onClick={onRescan}
              className={clsx(btn, 'text-slate-700 ring-1 ring-slate-200 ring-inset hover:bg-slate-100 dark:text-slate-200 dark:ring-slate-700 dark:hover:bg-slate-800')}
            >
              <RefreshCw className="h-4 w-4" aria-hidden />
              <span className="hidden md:inline">Rescan</span>
            </button>
          )}

          {onNewScan && (
            <button type="button" onClick={onNewScan} className={clsx(btn, 'bg-indigo-600 text-white shadow-soft hover:bg-indigo-500')}>
              <RotateCcw className="h-4 w-4" aria-hidden />
              <span className="hidden sm:inline">New scan</span>
            </button>
          )}

          {/* User Profile & Role Info */}
          {user && (
            <div className="flex items-center gap-2 pl-2 border-l border-slate-200 dark:border-slate-800">
              <span
                className={clsx(
                  'hidden sm:inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-bold ring-1 ring-inset',
                  roleBadge.cls
                )}
              >
                {roleBadge.label}
              </span>
              <div className="hidden xl:block text-left">
                <p className="text-xs font-bold text-slate-800 dark:text-slate-200 leading-none">{user.name}</p>
                <p className="text-[10px] text-slate-400 leading-tight truncate max-w-[120px]">{user.organization_name || user.email}</p>
              </div>
              <button
                type="button"
                onClick={onLogout}
                title="Log out of your account"
                className="inline-flex h-9 items-center gap-1.5 rounded-lg px-2.5 text-xs font-semibold text-rose-700 hover:bg-rose-50 dark:text-rose-400 dark:hover:bg-rose-950/40 transition"
              >
                <LogOut className="h-4 w-4" />
                <span className="hidden md:inline">Logout</span>
              </button>
            </div>
          )}

          <ThemeToggle />
        </div>
      </div>
    </header>
  )
}
