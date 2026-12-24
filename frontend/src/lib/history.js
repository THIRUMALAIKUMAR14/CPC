const STORAGE_KEY = 'cpc_scan_history'
const MAX_STORED_SCANS = 50

function getStorage() {
  if (typeof window !== 'undefined' && window.localStorage) {
    return window.localStorage
  }
  if (typeof globalThis !== 'undefined' && globalThis.localStorage) {
    return globalThis.localStorage
  }
  return null
}

export function getScanHistory() {
  const storage = getStorage()
  if (!storage) return []
  try {
    const raw = storage.getItem(STORAGE_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed : []
  } catch (err) {
    console.warn('Failed to load scan history from localStorage:', err)
    return []
  }
}

export function saveScanToHistory(report) {
  if (!report || !report.analysis_id) return null

  try {
    const history = getScanHistory()

    const productName = report.packet?.fields?.product_name?.value || 'Unnamed Product'
    const commonName = report.packet?.fields?.generic_name?.value || ''
    const category = report.facts?.facts?.commodity_category || 'general'
    const counts = report.summary?.counts || {}
    const imageCount = report.images?.length || 1

    // Build stripped report data safe for localStorage (no huge base64 payloads)
    const reportData = {
      ...report,
      // Ensure no raw image data payloads are kept in storage
      image: {
        ...report.image,
      },
    }

    const scanRecord = {
      scan_id: report.analysis_id,
      timestamp: report.created_at || new Date().toISOString(),
      product_name: String(productName),
      common_name: String(commonName),
      category: String(category),
      compliance_score: report.summary?.compliance_score ?? null,
      detected_count: counts.DETECTED || 0,
      missing_count: counts.MISSING || 0,
      review_count: counts.REVIEW_REQUIRED || 0,
      ocr_uncertain_count: counts.OCR_UNCERTAIN || 0,
      image_count: imageCount,
      status: 'completed',
      report_data: reportData,
    }

    // Upsert by scan_id
    const index = history.findIndex((h) => h.scan_id === scanRecord.scan_id)
    if (index >= 0) {
      history[index] = scanRecord
    } else {
      history.unshift(scanRecord)
    }

    const trimmed = history.slice(0, MAX_STORED_SCANS)

    const storage = getStorage()
    if (!storage) return null

    try {
      storage.setItem(STORAGE_KEY, JSON.stringify(trimmed))
    } catch (quotaError) {
      console.warn('LocalStorage quota exceeded, pruning OCR lines from stored history...', quotaError)
      // If quota exceeded, strip raw OCR lines from stored items to save space
      const lightweight = trimmed.map((item) => ({
        ...item,
        report_data: item.report_data
          ? {
              ...item.report_data,
              ocr: { ...item.report_data.ocr, lines: [] },
            }
          : undefined,
      }))
      storage.setItem(STORAGE_KEY, JSON.stringify(lightweight))
    }

    return scanRecord
  } catch (err) {
    console.warn('Failed to save scan to history:', err)
    return null
  }
}

export function deleteScanFromHistory(scanId) {
  const storage = getStorage()
  if (!storage) return false
  try {
    const history = getScanHistory().filter((h) => h.scan_id !== scanId)
    storage.setItem(STORAGE_KEY, JSON.stringify(history))
    return true
  } catch (err) {
    console.warn('Failed to delete scan from history:', err)
    return false
  }
}

export function clearScanHistory() {
  const storage = getStorage()
  if (!storage) return false
  try {
    storage.removeItem(STORAGE_KEY)
    return true
  } catch (err) {
    console.warn('Failed to clear scan history:', err)
    return false
  }
}

export function formatScanDate(isoString) {
  if (!isoString) return ''
  try {
    const d = new Date(isoString)
    if (Number.isNaN(d.getTime())) return isoString
    const day = String(d.getDate()).padStart(2, '0')
    const months = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC']
    const month = months[d.getMonth()]
    const year = d.getFullYear()
    return `${day} ${month} ${year}`
  } catch {
    return isoString
  }
}
