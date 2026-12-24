import { createContext, useContext } from 'react'

export const StoreContext = createContext(null)

export function useStore() {
  const ctx = useContext(StoreContext)
  if (!ctx) throw new Error('useStore must be used inside <StoreProvider>')
  return ctx
}

/** Report images (falls back to a single entry for reports created before multi-image support). */
export function reportImages(report) {
  if (report.images?.length) return report.images
  return [{ index: 0, filename: report.image.filename, side: '', width: report.image.width, height: report.image.height,
    quality: report.image_quality, line_count: report.ocr.lines.length }]
}
