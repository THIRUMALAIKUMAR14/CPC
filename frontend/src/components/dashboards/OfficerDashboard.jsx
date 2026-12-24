import { useState } from 'react'
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Download,
  FileCheck2,
  FileDown,
  History,
  Info,
  Layers,
  PackageSearch,
  PlusCircle,
  Printer,
  RotateCcw,
  Scale,
  Shield,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from 'lucide-react'
import ScanHistoryView from './ScanHistoryView.jsx'
import BeforePrintingChecker from '../upload/BeforePrintingChecker.jsx'
import BulkScreeningView from '../upload/BulkScreeningView.jsx'


export default function OfficerDashboard({
  user,
  activeTab,
  setActiveTab,
  displayReport,
  onNewScan,
  onOpenScan,
  childrenScreening, // Renders the screening upload or results workspace
}) {
  return (
    <div className="mx-auto flex w-full max-w-[1600px] flex-col gap-6 px-4 py-6 sm:px-6">
      {/* Official Legal Metrology Disclaimer Banner */}
      <div className="rounded-2xl border border-blue-200 bg-blue-50/70 p-4 text-xs text-blue-950 dark:border-blue-900/60 dark:bg-blue-950/40 dark:text-blue-200">
        <div className="flex items-start gap-3">
          <Scale className="h-5 w-5 shrink-0 text-blue-700 dark:text-blue-400 mt-0.5" />
          <div className="space-y-1">
            <p className="font-bold tracking-tight text-sm text-blue-900 dark:text-blue-100">
              Official Enforcement Screening Notice — Legal Metrology (Packaged Commodities) Rules, 2011
            </p>
            <p className="leading-relaxed">
              This screening tool assists authorized officers in preliminary inspection of packaged-commodity declarations. 
              <strong> Findings are screening indicators and do not constitute a final legal determination or statutory penalty order.</strong> 
              All measurements and OCR readings should be corroborated against physical packaging evidence.
            </p>
          </div>
        </div>
      </div>

      {/* Role Navigation Bar */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200/80 pb-3 dark:border-slate-800">
        <div className="flex items-center gap-2">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-amber-600 text-white shadow-soft">
            <Scale className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-bold text-slate-900 dark:text-white">
              Inspector Enforcement Portal
            </h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Officer: {user?.name || 'Inspector'} · {user?.organization_name || 'Legal Metrology Department'}
            </p>
          </div>
        </div>

        <nav className="flex flex-wrap space-x-1 rounded-xl bg-slate-100 p-1 dark:bg-slate-900">
          {[
            { id: 'dashboard', label: 'Dashboard', icon: Shield },
            { id: 'scan', label: 'New Product Scan', icon: PlusCircle },
            { id: 'results', label: 'Screening Results', icon: FileCheck2, disabled: !displayReport },
            { id: 'before_printing', label: 'Pre-Printing Proofs', icon: Printer },
            { id: 'bulk', label: 'Bulk Inspection', icon: Layers },
            { id: 'history', label: 'Scan History', icon: History },
            { id: 'reports', label: 'Reports', icon: FileDown },
          ].map((tab) => {
            const Icon = tab.icon
            const active = activeTab === tab.id
            return (
              <button
                key={tab.id}
                type="button"
                disabled={tab.disabled}
                onClick={() => setActiveTab(tab.id)}
                className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  active
                    ? 'bg-white text-indigo-700 shadow-sm dark:bg-slate-800 dark:text-indigo-400'
                    : tab.disabled
                    ? 'opacity-40 cursor-not-allowed text-slate-400'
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
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <span className="text-xs font-semibold text-slate-500 uppercase">Enforcement Jurisdiction</span>
              <p className="mt-2 text-xl font-bold text-slate-900 dark:text-white">Rule 3 to 26</p>
              <p className="mt-1 text-xs text-slate-500">Legal Metrology Act, 2009</p>
            </div>
            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <span className="text-xs font-semibold text-slate-500 uppercase">Screening Mode</span>
              <p className="mt-2 text-xl font-bold text-emerald-600">Active / Accurate</p>
              <p className="mt-1 text-xs text-slate-500">Multilingual OCR + Rules Engine</p>
            </div>
            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <span className="text-xs font-semibold text-slate-500 uppercase">Mandatory Declarations</span>
              <p className="mt-2 text-xl font-bold text-slate-900 dark:text-white">All 8 In-Force</p>
              <p className="mt-1 text-xs text-slate-500">MRP, Qty, Dates, Contact, Country</p>
            </div>
            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <span className="text-xs font-semibold text-slate-500 uppercase">Active Screening</span>
              <p className="mt-2 text-xl font-bold text-indigo-600">
                {displayReport ? displayReport.summary?.compliance_score + '% Score' : 'Ready'}
              </p>
              <button
                type="button"
                onClick={() => setActiveTab('scan')}
                className="mt-1 text-xs font-semibold text-indigo-600 hover:underline dark:text-indigo-400"
              >
                Launch Scanner →
              </button>
            </div>
          </div>

          {/* Quick CTA to start screening */}
          <div className="rounded-2xl border border-indigo-100 bg-gradient-to-r from-indigo-50 to-purple-50 p-6 dark:border-indigo-900/60 dark:from-indigo-950/40 dark:to-purple-950/40 flex flex-col sm:flex-row items-center justify-between gap-4">
            <div>
              <h2 className="text-base font-bold text-slate-900 dark:text-white">
                Initiate New Package Screening Inspection
              </h2>
              <p className="text-xs text-slate-600 dark:text-slate-300 mt-1 max-w-xl">
                Upload up to 6 panels of a packaged commodity (front, back, sides). The OCR engine detects text, evaluates 49 rules, calculates font height requirements, and flags violations.
              </p>
            </div>
            <button
              type="button"
              onClick={() => {
                onNewScan?.()
                setActiveTab('scan')
              }}
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-700 px-4 py-2.5 text-xs font-bold text-white shadow-md hover:bg-indigo-800 dark:bg-indigo-600 transition shrink-0"
            >
              <PlusCircle className="h-4 w-4" />
              <span>Start Label Scan</span>
            </button>
          </div>

          {/* Inspection History */}
          <ScanHistoryView
            onOpenScan={(scan) => {
              onOpenScan(scan)
              setActiveTab('results')
            }}
            title="Inspection History & Evidence Archive"
            subtitle="Scans stored in MongoDB with full violation details and evidence"
          />
        </div>
      )}

      {/* --- SCAN TAB --- */}
      {activeTab === 'scan' && childrenScreening}

      {/* --- SCREENING RESULTS TAB --- */}
      {activeTab === 'results' && childrenScreening}

      {/* --- BEFORE-PRINTING TAB --- */}
      {activeTab === 'before_printing' && (
        <BeforePrintingChecker
          onScreeningComplete={(rep) => {
            onOpenScan?.(rep)
            setActiveTab('results')
          }}
        />
      )}

      {/* --- BULK INSPECTION TAB --- */}
      {activeTab === 'bulk' && (
        <BulkScreeningView
          onOpenScan={(item) => {
            onOpenScan?.(item)
            setActiveTab('results')
          }}
        />
      )}

      {/* --- SCAN HISTORY TAB --- */}
      {activeTab === 'history' && (
        <ScanHistoryView
          onOpenScan={(scan) => {
            onOpenScan(scan)
            setActiveTab('results')
          }}
          title="Inspection Audit History"
          subtitle="Review previous packaging scans, rule evaluation results, and evidence tags"
        />
      )}

      {/* --- REPORTS TAB --- */}
      {activeTab === 'reports' && (
        <ScanHistoryView
          onOpenScan={(scan) => {
            onOpenScan(scan)
            setActiveTab('results')
          }}
          title="Inspection Compliance Reports (PDF)"
          subtitle="Generate and download statutory compliance screening certificates and reports"
        />
      )}
    </div>
  )
}
