import { useCallback, useEffect, useRef, useState } from 'react'
import { Loader2, RefreshCw } from 'lucide-react'
import * as api from './api.js'
import DetailsTabs from './components/details/DetailsTabs.jsx'
import Skeleton from './components/common/Skeleton.jsx'
import { useToast } from './components/common/toastContext.js'
import Footer from './components/layout/Footer.jsx'
import RulesDrawer from './components/layout/RulesDrawer.jsx'
import ScanHistoryDrawer from './components/layout/ScanHistoryDrawer.jsx'
import TopBar from './components/layout/TopBar.jsx'
import ContextDrawer from './components/product/ContextDrawer.jsx'
import ProductStrip from './components/product/ProductStrip.jsx'
import OcrDetectionCard from './components/results/OcrDetectionCard.jsx'
import ContextNotices from './components/results/ContextNotices.jsx'
import RescanComparison from './components/results/RescanComparison.jsx'
import StatusBoard from './components/results/StatusBoard.jsx'
import LabelCorrectionAssistant from './components/results/LabelCorrectionAssistant.jsx'
import ReviewerNotesCard from './components/results/ReviewerNotesCard.jsx'
import UploadScreen from './components/upload/UploadScreen.jsx'

import { saveScanToHistory } from './lib/history.js'
import { useStore } from './state/context.js'
import { useAuth } from './state/AuthContext.jsx'
import LoginPage from './components/auth/LoginPage.jsx'
import SignupPage from './components/auth/SignupPage.jsx'
import AdminDashboard from './components/dashboards/AdminDashboard.jsx'
import OfficerDashboard from './components/dashboards/OfficerDashboard.jsx'
import ManufacturerDashboard from './components/dashboards/ManufacturerDashboard.jsx'
import RetailerDashboard from './components/dashboards/RetailerDashboard.jsx'

export default function App() {
  const { user, loading: authLoading, logoutUser } = useAuth()
  const [authPage, setAuthPage] = useState('login') // 'login' | 'signup'
  const [roleTab, setRoleTab] = useState('dashboard') // role-specific subtab

  const { state, dispatch, reset, setReport, orderedImages, startRescan, setActiveView } = useStore()
  const toast = useToast()
  const [health, setHealth] = useState(null)
  const [healthError, setHealthError] = useState(null)
  const [rulesInfo, setRulesInfo] = useState(null)
  const [rulesOpen, setRulesOpen] = useState(false)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [contextOpen, setContextOpen] = useState(0) // >0 = open; value is a remount key
  const [loadingLink, setLoadingLink] = useState(() => new URLSearchParams(window.location.search).has('analysis'))
  const timers = useRef([])

  // Reset tab when user changes
  useEffect(() => {
    if (user?.role === 'admin') setRoleTab('overview')
    else setRoleTab('dashboard')
  }, [user?.role])

  // backend health: poll until the OCR model is ready; tell the user once if the backend is unreachable
  useEffect(() => {
    let timer
    let cancelled = false
    let warned = false
    const poll = async () => {
      try {
        const h = await api.getHealth()
        if (cancelled) return
        setHealth(h)
        setHealthError(null)
        if (!h.ocr_ready && !h.ocr_error) timer = setTimeout(poll, 3000)
      } catch (err) {
        if (cancelled) return
        const msg = api.errorMessage(err)
        setHealthError(msg)
        if (!warned) toast.error('Backend unreachable', msg)
        warned = true
        timer = setTimeout(poll, 5000)
      }
    }
    poll()
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [toast])

  useEffect(() => {
    if (health && !rulesInfo) api.getRules().then(setRulesInfo).catch(() => {})
  }, [health, rulesInfo])

  // ?analysis=<id> reopens a stored analysis (refresh, shared link); photos then come from the server
  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get('analysis')
    if (!id) return
    api
      .getAnalysis(id)
      .then((r) => {
        setReport(r, [])
        saveScanToHistory(r)
      })
      .catch((err) => {
        toast.error('Could not open analysis', api.errorMessage(err))
        reset()
      })
      .finally(() => setLoadingLink(false))
  }, [setReport, reset, toast])

  useEffect(() => () => timers.current.forEach(clearTimeout), [])

  const runAnalyze = async (facts) => {
    const ordered = orderedImages
    dispatch({ type: 'start' }) // Step 1: Uploading...
    timers.current.forEach(clearTimeout)
    try {
      const report = await api.analyze(
        ordered.map((im) => ({ file: im.file, side: im.side })),
        facts,
        {
          onUploaded: () => {
            dispatch({ type: 'step', step: 2 }) // Step 2: Preparing image...
            const perPhoto = 1800
            timers.current.push(setTimeout(() => dispatch({ type: 'step', step: 3 }), 300)) // Step 3: Reading text...
            timers.current.push(setTimeout(() => dispatch({ type: 'step', step: 4 }), 300 + perPhoto * ordered.length)) // Step 4: Extracting information...
            timers.current.push(setTimeout(() => dispatch({ type: 'step', step: 5 }), 300 + perPhoto * ordered.length + 800)) // Step 5: Checking rules...
            timers.current.push(setTimeout(() => dispatch({ type: 'step', step: 6 }), 300 + perPhoto * ordered.length + 1300)) // Step 6: Calculating score...
          },
        },
      )
      timers.current.forEach(clearTimeout)
      dispatch({ type: 'step', step: 7 }) // Step 7: Complete
      setReport(report, ordered.map((im) => im.id))
      saveScanToHistory(report)
      window.dispatchEvent(new CustomEvent('cpc:scan_saved', { detail: { scanId: report.analysis_id } }))
      window.scrollTo({ top: 0 })
      // If officer, automatically switch to results tab
      if (user?.role === 'officer') {
        setRoleTab('results')
      }
    } catch (err) {
      timers.current.forEach(clearTimeout)
      dispatch({ type: 'fail' })
      toast.error('Analysis failed', api.errorMessage(err))
    }
  }

  const applyContext = async (facts, fields) => {
    try {
      const report = await api.reevaluate(state.report.analysis_id, facts, fields)
      dispatch({ type: 'report', report })
      toast.success('Rules re-checked', `Revision ${report.revision}`)
    } catch (err) {
      toast.error('Re-check failed', api.errorMessage(err))
      throw err
    }
  }

  const scrollToProduct = () =>
    document.getElementById('product-strip')?.scrollIntoView({ behavior: 'smooth', block: 'start' })

  const showRule = useCallback(
    (r, target) => {
      dispatch({
        type: 'show',
        imageIndex: target.imageIndex,
        highlight: {
          lineIndices: target.lineIndices,
          boxes: target.boxes,
          status: r.status,
          label: `${r.sub_rule} ${r.title}`,
        },
      })
      const ocrSection = document.getElementById('ocr-detection')
      if (ocrSection) {
        ocrSection.scrollIntoView({ behavior: 'smooth', block: 'start' })
      } else {
        scrollToProduct()
      }
    },
    [dispatch],
  )

  const showLines = useCallback(
    (lineIndices, label) => {
      const line = state.report?.ocr.lines.find((ln) => ln.index === lineIndices[0])
      if (!line) return
      dispatch({
        type: 'show',
        imageIndex: line.image_index ?? 0,
        highlight: { lineIndices, boxes: [], status: null, label },
      })
      const ocrSection = document.getElementById('ocr-detection')
      if (ocrSection) {
        ocrSection.scrollIntoView({ behavior: 'smooth', block: 'start' })
      } else {
        scrollToProduct()
      }
    },
    [dispatch, state.report],
  )

  const handleOpenScan = async (item) => {
    if (item?.report_data) {
      setReport(item.report_data, [])
      window.scrollTo({ top: 0 })
      return
    }
    const scanId = item?.scan_id || item?.scanId || item?.id || item?.analysis_id
    if (scanId) {
      try {
        const fullScan = await api.getScanById(scanId)
        if (fullScan?.report_data) {
          setReport(fullScan.report_data, [])
        } else {
          const rep = await api.getAnalysis(scanId)
          setReport(rep, [])
        }
        window.scrollTo({ top: 0 })
      } catch (err) {
        toast.error('Failed to open scan', api.errorMessage(err))
      }
    }
  }

  const report = state.phase === 'results' ? state.report : null
  const displayReport = state.activeView === 'previous' && state.previousReport ? state.previousReport : report

  // If session is checking
  if (authLoading) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-slate-50 dark:bg-slate-950">
        <Loader2 className="h-10 w-10 animate-spin text-indigo-600" />
        <p className="mt-4 text-sm font-semibold text-slate-600 dark:text-slate-400">
          Loading Legal Metrology Screening System...
        </p>
      </div>
    )
  }

  // If unauthenticated: show Login or Signup
  if (!user) {
    return authPage === 'signup' ? (
      <SignupPage onNavigateLogin={() => setAuthPage('login')} />
    ) : (
      <LoginPage onNavigateSignup={() => setAuthPage('signup')} />
    )
  }

  // The screening workspace: Upload screen or Results Board
  const screeningWorkspace = displayReport ? (
    <main className="mx-auto flex w-full max-w-[1600px] flex-col gap-6 py-2">
      <div id="product-strip" className="scroll-mt-20">
        <ProductStrip report={displayReport} onEdit={() => setContextOpen((k) => k + 1)} onRescan={startRescan} />
      </div>
      {state.previousReport && report && (
        <RescanComparison
          previousReport={state.previousReport}
          currentReport={report}
          activeView={state.activeView}
          onViewSwitch={setActiveView}
        />
      )}
      {displayReport.global_flags.some((g) => g.level === 'warning') && (
        <ul className="flex flex-col gap-2">
          {displayReport.global_flags
            .filter((g) => g.level === 'warning')
            .map((g) => (
              <li
                key={g.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-amber-50 px-4 py-2.5 text-sm text-amber-900 ring-1 ring-amber-200 ring-inset dark:bg-amber-950/40 dark:text-amber-200 dark:ring-amber-900"
              >
                <span>{g.message}</span>
                {g.id === 'image_quality' && (
                  <button
                    type="button"
                    onClick={startRescan}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-amber-200/80 px-3 py-1 text-xs font-semibold text-amber-950 hover:bg-amber-300 dark:bg-amber-900/60 dark:text-amber-100 dark:hover:bg-amber-800 transition"
                  >
                    <RefreshCw className="h-3.5 w-3.5" aria-hidden />
                    Retake / Rescan
                  </button>
                )}
              </li>
            ))}
        </ul>
      )}
      <ContextNotices report={displayReport} onEdit={() => setContextOpen((k) => k + 1)} />
      <LabelCorrectionAssistant report={displayReport} onShowRule={showRule} onRescan={startRescan} />
      <StatusBoard report={displayReport} onShow={showRule} onConfirmFacts={() => setContextOpen((k) => k + 1)} />
      <OcrDetectionCard report={displayReport} />
      <ReviewerNotesCard report={displayReport} user={user} />
      <DetailsTabs report={displayReport} onShowLines={showLines} />

    </main>
  ) : loadingLink ? (
    <main className="mx-auto flex w-full max-w-[1600px] flex-col gap-6 py-2" aria-busy="true">
      <Skeleton className="h-56 rounded-2xl" />
      <div className="grid gap-6 md:grid-cols-2 xl:grid-cols-4">
        {[1, 2, 3, 4].map((i) => (
          <Skeleton key={i} className="h-80 rounded-2xl" />
        ))}
      </div>
    </main>
  ) : (
    <UploadScreen factDefinitions={rulesInfo?.fact_definitions} onAnalyze={runAnalyze} />
  )

  return (
    <div className="flex min-h-screen flex-col bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100">
      <TopBar
        health={health}
        healthError={healthError}
        onRules={() => setRulesOpen(true)}
        pdfHref={displayReport ? api.pdfUrl(displayReport.analysis_id) : null}
        onNewScan={
          report
            ? () => {
                reset()
                if (user?.role === 'officer') setRoleTab('scan')
                if (user?.role === 'manufacturer' || user?.role === 'retailer') setRoleTab('scan')
              }
            : null
        }
        onHistory={() => setHistoryOpen(true)}
        onRescan={report ? startRescan : null}
        user={user}
        onLogout={logoutUser}
      />

      {/* Render Role-Specific Dashboard */}
      {user.role === 'admin' ? (
        <AdminDashboard health={health} onOpenScan={handleOpenScan} />
      ) : user.role === 'officer' ? (
        <OfficerDashboard
          user={user}
          activeTab={roleTab}
          setActiveTab={setRoleTab}
          displayReport={displayReport}
          onNewScan={() => {
            reset()
            setRoleTab('scan')
          }}
          onOpenScan={handleOpenScan}
          childrenScreening={screeningWorkspace}
        />
      ) : user.role === 'manufacturer' ? (
        <ManufacturerDashboard
          user={user}
          activeTab={roleTab}
          setActiveTab={setRoleTab}
          displayReport={displayReport}
          onNewScan={() => {
            reset()
            setRoleTab('scan')
          }}
          onOpenScan={handleOpenScan}
          childrenScreening={screeningWorkspace}
        />
      ) : (
        <RetailerDashboard
          user={user}
          activeTab={roleTab}
          setActiveTab={setRoleTab}
          displayReport={displayReport}
          onNewScan={() => {
            reset()
            setRoleTab('scan')
          }}
          onOpenScan={handleOpenScan}
          childrenScreening={screeningWorkspace}
        />
      )}

      <Footer report={displayReport} health={health} />
      <RulesDrawer open={rulesOpen} onClose={() => setRulesOpen(false)} rulesInfo={rulesInfo} />
      <ScanHistoryDrawer open={historyOpen} onClose={() => setHistoryOpen(false)} onOpenScan={handleOpenScan} />
      {displayReport && contextOpen > 0 && (
        <ContextDrawer
          key={contextOpen}
          open
          onClose={() => setContextOpen(0)}
          report={displayReport}
          factDefinitions={rulesInfo?.fact_definitions}
          onApply={applyContext}
        />
      )}
    </div>
  )
}
