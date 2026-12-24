import { useState } from 'react'
import {
  FileDown,
  History,
  LayoutDashboard,
  Layers,
  PlusCircle,
  Printer,
  ScanLine,
  ShieldCheck,
  ShoppingBag,
  Store,
} from 'lucide-react'
import ScanHistoryView from './ScanHistoryView.jsx'
import BeforePrintingChecker from '../upload/BeforePrintingChecker.jsx'
import BulkScreeningView from '../upload/BulkScreeningView.jsx'


export default function RetailerDashboard({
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
      {/* Retailer Brand Banner */}
      <div className="rounded-2xl border border-sky-200 bg-sky-50/70 p-4 text-xs text-sky-950 dark:border-sky-900/60 dark:bg-sky-950/40 dark:text-sky-200">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-sky-600 text-white shadow-soft">
              <Store className="h-5 w-5" />
            </div>
            <div>
              <p className="font-bold text-sm text-sky-900 dark:text-sky-100">
                {user?.organization_name || 'Retail Store Compliance Station'}
              </p>
              <p className="text-sky-800 dark:text-sky-300">
                Inbound Goods & Shelf-Readiness Verification · Legal Metrology (Packaged Commodities) Rules, 2011
              </p>
            </div>
          </div>
          <span className="hidden sm:inline-flex rounded-full bg-sky-100 px-3 py-1 font-bold text-sky-800 dark:bg-sky-900/60 dark:text-sky-200 text-xs">
            Authorized Retailer
          </span>
        </div>
      </div>

      {/* Role Navigation Bar */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200/80 pb-3 dark:border-slate-800">
        <div className="flex items-center gap-2">
          <h1 className="text-lg font-bold text-slate-900 dark:text-white">
            Retail Goods Verification
          </h1>
          <span className="text-xs text-slate-400">· Fast Shelf Check</span>
        </div>

        <nav className="flex flex-wrap space-x-1 rounded-xl bg-slate-100 p-1 dark:bg-slate-900">
          {[
            { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
            { id: 'scan', label: 'Scan Product', icon: PlusCircle },
            { id: 'before_printing', label: 'Before-Printing Proofs', icon: Printer },
            { id: 'bulk', label: 'Bulk Screening', icon: Layers },
            { id: 'history', label: 'My Scan History', icon: History },
            { id: 'reports', label: 'Reports', icon: FileDown },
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
              <span className="text-xs font-semibold text-slate-500 uppercase">MRP Compliance</span>
              <p className="mt-2 text-2xl font-bold text-slate-900 dark:text-white">Inclusive of All Taxes</p>
              <p className="mt-1 text-xs text-slate-500">Detect missing tax declarations or altered pricing</p>
            </div>
            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <span className="text-xs font-semibold text-slate-500 uppercase">Inbound Receiving</span>
              <p className="mt-2 text-2xl font-bold text-sky-600">Quick Label Inspection</p>
              <p className="mt-1 text-xs text-slate-500">Verify dates, manufacturer, and net quantity before stocking</p>
            </div>
            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <span className="text-xs font-semibold text-slate-500 uppercase">Protection</span>
              <p className="mt-2 text-2xl font-bold text-emerald-600">Avoid Shelf Violations</p>
              <p className="mt-1 text-xs text-slate-500">Instant rule assessment with OCR evidence</p>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900 flex flex-col sm:flex-row items-center justify-between gap-4">
            <div>
              <h2 className="text-base font-bold text-slate-900 dark:text-white">
                Inspect Inbound Consignment Label
              </h2>
              <p className="text-xs text-slate-600 dark:text-slate-400 mt-1 max-w-xl">
                Snap or upload photos of packaged items delivered from suppliers. Ensure retail compliance with Legal Metrology declarations before shelf placement.
              </p>
            </div>
            <button
              type="button"
              onClick={() => {
                onNewScan?.()
                setActiveTab('scan')
              }}
              className="inline-flex items-center gap-2 rounded-xl bg-sky-600 px-4 py-2.5 text-xs font-bold text-white shadow-md hover:bg-sky-500 transition shrink-0"
            >
              <PlusCircle className="h-4 w-4" />
              <span>Scan Product</span>
            </button>
          </div>

          <ScanHistoryView
            onOpenScan={(scan) => {
              onOpenScan(scan)
              setActiveTab('scan')
            }}
            title="My Store Scan History"
            subtitle="Recent products inspected by your retail store"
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

      {/* --- MY SCAN HISTORY TAB --- */}
      {activeTab === 'history' && (
        <ScanHistoryView
          onOpenScan={(scan) => {
            onOpenScan(scan)
            setActiveTab('scan')
          }}
          title="Store Scan Audit History"
          subtitle="All scans performed by your retail staff"
        />
      )}

      {/* --- REPORTS TAB --- */}
      {activeTab === 'reports' && (
        <ScanHistoryView
          onOpenScan={(scan) => {
            onOpenScan(scan)
            setActiveTab('scan')
          }}
          title="Consignment Screening Reports"
          subtitle="Download certified screening summaries for supplier verification"
        />
      )}
    </div>
  )
}
