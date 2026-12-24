import { useState } from 'react'
import {
  Briefcase,
  CheckCircle2,
  FileDown,
  History,
  LayoutDashboard,
  Layers,
  Package,
  PlusCircle,
  Printer,
  ShieldCheck,
  TrendingUp,
} from 'lucide-react'
import ScanHistoryView from './ScanHistoryView.jsx'
import BeforePrintingChecker from '../upload/BeforePrintingChecker.jsx'
import BulkScreeningView from '../upload/BulkScreeningView.jsx'

export default function ManufacturerDashboard({
  user,
  activeTab,
  setActiveTab,
  displayReport,
  onNewScan,
  onOpenScan,
  childrenScreening,
}) {
  return (
    <div className="mx-auto flex w-full max-w-[1600px] flex-col gap-6 px-4 py-6 sm:px-6">
      {/* Business Brand Banner */}
      <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-4 text-xs text-emerald-950 dark:border-emerald-900/60 dark:bg-emerald-950/40 dark:text-emerald-200">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-600 text-white shadow-soft">
              <Briefcase className="h-5 w-5" />
            </div>
            <div>
              <p className="font-bold text-sm text-emerald-900 dark:text-emerald-100">
                {user?.organization_name || 'Manufacturer / Packer / Importer Portal'}
              </p>
              <p className="text-emerald-800 dark:text-emerald-300">
                Pre-market Packaging Compliance Screening · Legal Metrology (Packaged Commodities) Rules, 2011
              </p>
            </div>
          </div>
          <span className="hidden sm:inline-flex rounded-full bg-emerald-100 px-3 py-1 font-bold text-emerald-800 dark:bg-emerald-900/60 dark:text-emerald-200 text-xs">
            Business Partner
          </span>
        </div>
      </div>

      {/* Role Navigation Bar */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200/80 pb-3 dark:border-slate-800">
        <div className="flex items-center gap-2">
          <h1 className="text-lg font-bold text-slate-900 dark:text-white">
            Packaging Compliance Hub
          </h1>
          <span className="text-xs text-slate-400">· Private Scans Only</span>
        </div>

        <nav className="flex flex-wrap space-x-1 rounded-xl bg-slate-100 p-1 dark:bg-slate-900">
          {[
            { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
            { id: 'scan', label: 'Scan Product Label', icon: PlusCircle },
            { id: 'before_printing', label: 'Before-Printing Proofs', icon: Printer },
            { id: 'bulk', label: 'Bulk Screening', icon: Layers },
            { id: 'history', label: 'My Products / Scans', icon: Package },
            { id: 'reports', label: 'Screening Reports', icon: FileDown },
          ].map((tab) => {
            const Icon = tab.icon
            const active = activeTab === tab.id
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  active
                    ? 'bg-white text-indigo-700 shadow-sm dark:bg-slate-800 dark:text-indigo-400'
                    : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white'
                }`}
              >
                <Icon className="h-4 w-4" />
                <span>{tab.label}</span>
              </button>
            )
          })}
        </nav>
      </div>


      {/* --- DASHBOARD TAB --- */}
      {activeTab === 'dashboard' && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <span className="text-xs font-semibold text-slate-500 uppercase">Pre-Market Assurance</span>
              <p className="mt-2 text-2xl font-bold text-slate-900 dark:text-white">Zero Packaging Seizure</p>
              <p className="mt-1 text-xs text-slate-500">Detect mandatory label omissions prior to print</p>
            </div>
            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <span className="text-xs font-semibold text-slate-500 uppercase">Screening Engine</span>
              <p className="mt-2 text-2xl font-bold text-emerald-600">49 Rules Checked</p>
              <p className="mt-1 text-xs text-slate-500">Includes Table-I numeral height & unit formatting</p>
            </div>
            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <span className="text-xs font-semibold text-slate-500 uppercase">Data Confidentiality</span>
              <p className="mt-2 text-2xl font-bold text-indigo-600">Encrypted & Scoped</p>
              <p className="mt-1 text-xs text-slate-500">Only your authorized team has access to scans</p>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900 flex flex-col sm:flex-row items-center justify-between gap-4">
            <div>
              <h2 className="text-base font-bold text-slate-900 dark:text-white">
                Verify New Packaging Proof
              </h2>
              <p className="text-xs text-slate-600 dark:text-slate-400 mt-1 max-w-xl">
                Upload artwork proofs, label renders, or photos of your packaged commodities to verify compliance with manufacturer name, net quantity, MRP format, mfg dates, consumer care, and country of origin.
              </p>
            </div>
            <button
              type="button"
              onClick={() => {
                onNewScan?.()
                setActiveTab('scan')
              }}
              className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2.5 text-xs font-bold text-white shadow-md hover:bg-emerald-500 transition shrink-0"
            >
              <PlusCircle className="h-4 w-4" />
              <span>Scan Product Label</span>
            </button>
          </div>

          <ScanHistoryView
            onOpenScan={(scan) => {
              onOpenScan(scan)
              setActiveTab('scan')
            }}
            title="My Screened Products"
            subtitle="Private scan repository of your products"
          />
        </div>
      )}

      {/* --- SCAN TAB --- */}
      {activeTab === 'scan' && childrenScreening}

      {/* --- BEFORE-PRINTING TAB --- */}
      {activeTab === 'before_printing' && (
        <BeforePrintingChecker
          onScreeningComplete={(rep) => {
            onOpenScan?.(rep)
            setActiveTab('scan')
          }}
        />
      )}

      {/* --- BULK SCREENING TAB --- */}
      {activeTab === 'bulk' && (
        <BulkScreeningView
          onOpenScan={(item) => {
            onOpenScan?.(item)
            setActiveTab('scan')
          }}
        />
      )}

      {/* --- MY PRODUCTS TAB --- */}
      {activeTab === 'history' && (
        <ScanHistoryView
          onOpenScan={(scan) => {
            onOpenScan(scan)
            setActiveTab('scan')
          }}
          title="My Screened Products History"
          subtitle="All previous scans performed by your organization"
        />
      )}

      {/* --- REPORTS TAB --- */}
      {activeTab === 'reports' && (
        <ScanHistoryView
          onOpenScan={(scan) => {
            onOpenScan(scan)
            setActiveTab('scan')
          }}
          title="Compliance Screening Reports"
          subtitle="Download certified screening summaries for QA and packaging validation"
        />
      )}
    </div>
  )
}
