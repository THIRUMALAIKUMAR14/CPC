import clsx from 'clsx'
import {
  Bug,
  CheckCircle2,
  Eye,
  EyeOff,
  Layers,
  ScanSearch,
  Sparkles,
  Tag,
  X,
} from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { reportImages, useStore } from '../../state/context.js'
import { EXTRACTED_FIELDS, formatValue } from '../../lib/format.js'

function getConfidenceTier(conf) {
  if (conf >= 0.9) {
    return {
      name: 'High',
      color: '#10b981', // emerald-500
      strokeColor: '#059669',
      fillColor: 'rgba(16, 185, 129, 0.18)',
      badgeClass: 'bg-emerald-50 text-emerald-800 ring-emerald-600/20 dark:bg-emerald-950/50 dark:text-emerald-300',
      textClass: 'text-emerald-700 dark:text-emerald-400',
    }
  }
  if (conf >= 0.7) {
    return {
      name: 'Medium',
      color: '#f59e0b', // amber-500
      strokeColor: '#d97706',
      fillColor: 'rgba(245, 158, 11, 0.18)',
      badgeClass: 'bg-amber-50 text-amber-800 ring-amber-600/20 dark:bg-amber-950/50 dark:text-amber-300',
      textClass: 'text-amber-700 dark:text-amber-400',
    }
  }
  return {
    name: 'Low',
    color: '#f43f5e', // rose-500
    strokeColor: '#e11d48',
    fillColor: 'rgba(244, 63, 94, 0.22)',
    badgeClass: 'bg-rose-50 text-rose-800 ring-rose-600/20 dark:bg-rose-950/50 dark:text-rose-300',
    textClass: 'text-rose-700 dark:text-rose-400',
  }
}

/** Ray-casting algorithm to test whether a 2D point [x, y] is inside polygon vs [[x, y], ...] */
function isPointInPolygon(point, vs) {
  const x = point[0]
  const y = point[1]
  let inside = false
  for (let i = 0, j = vs.length - 1; i < vs.length; j = i++) {
    const xi = vs[i][0]
    const yi = vs[i][1]
    const xj = vs[j][0]
    const yj = vs[j][1]
    const intersect = ((yi > y) !== (yj > y)) && (x < ((xj - xi) * (y - yi)) / (yj - yi) + xi)
    if (intersect) inside = !inside
  }
  return inside
}

/** Get 4-point quadrilateral points from an OCR line */
function getLinePolygon(ln) {
  if (ln.polygon && Array.isArray(ln.polygon) && ln.polygon.length >= 3) {
    return ln.polygon
  }
  const [x0, y0, x1, y1] = ln.bbox || [0, 0, 0, 0]
  return [
    [x0, y0],
    [x1, y0],
    [x1, y1],
    [x0, y1],
  ]
}

function drawLabelBadge(ctx, ln, pts, borderColor, isHighlight, baseStroke) {
  const minX = Math.min(...pts.map((p) => p[0]))
  const minY = Math.min(...pts.map((p) => p[1]))
  const labelText = ln.text.length > 28 ? `${ln.text.slice(0, 26)}…` : ln.text

  const fontSize = Math.max(11, baseStroke * 5)
  ctx.font = `bold ${fontSize}px sans-serif`
  const metrics = ctx.measureText(labelText)
  const padX = fontSize * 0.45
  const padY = fontSize * 0.28
  const boxW = metrics.width + padX * 2
  const boxH = fontSize + padY * 2
  const boxY = Math.max(minY - boxH - 2, 0)

  ctx.fillStyle = isHighlight ? 'rgba(15, 23, 42, 0.95)' : 'rgba(15, 23, 42, 0.85)'
  ctx.beginPath()
  if (ctx.roundRect) {
    ctx.roundRect(minX, boxY, boxW, boxH, baseStroke * 1.2)
  } else {
    ctx.rect(minX, boxY, boxW, boxH)
  }
  ctx.fill()

  ctx.strokeStyle = borderColor
  ctx.lineWidth = Math.max(1, baseStroke * 0.8)
  ctx.stroke()

  ctx.fillStyle = '#ffffff'
  ctx.fillText(labelText, minX + padX, boxY + fontSize)
}

export default function OcrDetectionCard({ report, onSelectLine }) {
  const { state, dispatch, imageSrc } = useStore()
  const images = reportImages(report)
  const currentPhotoIndex = state.viewer.imageIndex ?? 0
  const currentPhoto = images[Math.min(currentPhotoIndex, images.length - 1)] || images[0]

  const [localSelectedLine, setLocalSelectedLine] = useState(null)
  const [hoveredLineIndex, setHoveredLineIndex] = useState(null)
  const [showBoxes, setShowBoxes] = useState(true)
  const [showLabels, setShowLabels] = useState(false)
  const [showDebug, setShowDebug] = useState(false)
  const [tooltip, setTooltip] = useState({ visible: false, x: 0, y: 0, line: null })

  // Dimensions state tracked dynamically
  const [dims, setDims] = useState({
    naturalWidth: currentPhoto?.width || 0,
    naturalHeight: currentPhoto?.height || 0,
    displayedWidth: 0,
    displayedHeight: 0,
    scaleX: 1,
    scaleY: 1,
  })

  const containerRef = useRef(null)
  const imgRef = useRef(null)
  const canvasRef = useRef(null)

  // Current selected line from global highlight or local click
  const selectedLineIndex = state.viewer.highlight?.lineIndices?.[0] ?? localSelectedLine

  // All lines for current photo
  const photoLines = useMemo(() => {
    return (report?.ocr?.lines || []).filter((ln) => (ln.image_index ?? 0) === currentPhotoIndex)
  }, [report, currentPhotoIndex])

  // Map extracted fields to OCR lines and vice-versa
  const { lineToField, extractedFieldChips } = useMemo(() => {
    const lMap = new Map()
    const chips = []
    const fields = report?.packet?.fields || {}

    for (const [name, label] of EXTRACTED_FIELDS) {
      const f = fields[name]
      if (f && f.value !== null && f.value !== undefined && f.value !== '' && f.value !== 'Not found') {
        const lineIndices = f.line_indices || []
        const matchedIndices = [...lineIndices]
        if (matchedIndices.length === 0 && typeof f.value === 'string') {
          const s = f.value.toLowerCase().trim()
          for (const ln of report?.ocr?.lines || []) {
            if (ln.text.toLowerCase().includes(s) || s.includes(ln.text.toLowerCase())) {
              matchedIndices.push(ln.index)
            }
          }
        }

        chips.push({
          name,
          label,
          value: f.value,
          lineIndices: matchedIndices,
        })

        for (const idx of matchedIndices) {
          lMap.set(idx, { name, label, value: f.value })
        }
      }
    }

    return { lineToField: lMap, extractedFieldChips: chips }
  }, [report])

  // Statistics for this photo
  const stats = useMemo(() => {
    const total = photoLines.length
    if (total === 0) return { total: 0, avgConfidence: 0, high: 0, medium: 0, low: 0 }
    const sum = photoLines.reduce((acc, ln) => acc + (ln.confidence || 0), 0)
    const avg = (sum / total) * 100
    const high = photoLines.filter((ln) => ln.confidence >= 0.9).length
    const medium = photoLines.filter((ln) => ln.confidence >= 0.7 && ln.confidence < 0.9).length
    const low = photoLines.filter((ln) => ln.confidence < 0.7).length
    return {
      total,
      avgConfidence: Math.round(avg * 10) / 10,
      high,
      medium,
      low,
    }
  }, [photoLines])

  // Current selected line data
  const activeLine = useMemo(() => {
    if (selectedLineIndex == null) return null
    return (report?.ocr?.lines || []).find((ln) => ln.index === selectedLineIndex) || null
  }, [report, selectedLineIndex])

  const connectedField = activeLine ? lineToField.get(activeLine.index) : null

  // Handle image load event directly
  const handleImageLoad = () => {
    const img = imgRef.current
    if (!img) return
    const nw = img.naturalWidth || 1
    const nh = img.naturalHeight || 1
    const rect = img.getBoundingClientRect()
    if (rect.width > 0 && rect.height > 0) {
      setDims({
        naturalWidth: nw,
        naturalHeight: nh,
        displayedWidth: rect.width,
        displayedHeight: rect.height,
        scaleX: rect.width / nw,
        scaleY: rect.height / nh,
      })
    }
  }

  // Responsive observation with ResizeObserver
  useEffect(() => {
    const img = imgRef.current
    if (!img) return

    const measure = () => {
      const nw = img.naturalWidth || 1
      const nh = img.naturalHeight || 1
      const rect = img.getBoundingClientRect()
      const dw = rect.width
      const dh = rect.height

      if (dw > 0 && dh > 0) {
        setDims({
          naturalWidth: nw,
          naturalHeight: nh,
          displayedWidth: dw,
          displayedHeight: dh,
          scaleX: dw / nw,
          scaleY: dh / nh,
        })
      }
    }

    measure()

    const ro = new ResizeObserver(() => {
      measure()
    })

    ro.observe(img)
    if (containerRef.current) {
      ro.observe(containerRef.current)
    }

    window.addEventListener('resize', measure)
    return () => {
      ro.disconnect()
      window.removeEventListener('resize', measure)
    }
  }, [currentPhotoIndex])

  // Canvas drawing loop
  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    const { naturalWidth, naturalHeight, displayedWidth, displayedHeight, scaleX, scaleY } = dims

    if (displayedWidth === 0 || displayedHeight === 0 || naturalWidth === 0 || naturalHeight === 0) {
      return
    }

    const dpr = window.devicePixelRatio || 1
    canvas.width = Math.round(displayedWidth * dpr)
    canvas.height = Math.round(displayedHeight * dpr)
    canvas.style.width = `${displayedWidth}px`
    canvas.style.height = `${displayedHeight}px`

    ctx.save()
    ctx.scale(dpr * scaleX, dpr * scaleY)
    ctx.clearRect(0, 0, naturalWidth, naturalHeight)

    if (!showBoxes) {
      ctx.restore()
      return
    }

    // Base stroke scale in original pixels so stroke maintains ~1.5 - 2.5 screen pixels
    const baseStroke = Math.max(1.5, Math.min(naturalWidth, naturalHeight) / 500)

    // Draw normal boxes first, then hovered, then selected on top
    const normalLines = []
    let hoveredLineObj = null
    let selectedLineObj = null

    for (const ln of photoLines) {
      if (ln.index === selectedLineIndex) {
        selectedLineObj = ln
      } else if (ln.index === hoveredLineIndex) {
        hoveredLineObj = ln
      } else {
        normalLines.push(ln)
      }
    }

    const drawPolygonPath = (pts) => {
      ctx.beginPath()
      ctx.moveTo(pts[0][0], pts[0][1])
      for (let i = 1; i < pts.length; i++) {
        ctx.lineTo(pts[i][0], pts[i][1])
      }
      ctx.closePath()
    }

    // 1. Draw Normal Lines
    for (const ln of normalLines) {
      const pts = getLinePolygon(ln)
      const tier = getConfidenceTier(ln.confidence)

      drawPolygonPath(pts)
      ctx.fillStyle = tier.fillColor
      ctx.fill()
      ctx.strokeStyle = tier.color
      ctx.lineWidth = baseStroke
      ctx.stroke()

      if (showLabels) {
        drawLabelBadge(ctx, ln, pts, tier.color, false, baseStroke)
      }
    }

    // 2. Draw Hovered Line
    if (hoveredLineObj) {
      const pts = getLinePolygon(hoveredLineObj)

      drawPolygonPath(pts)
      ctx.fillStyle = 'rgba(255, 255, 255, 0.28)'
      ctx.fill()
      ctx.strokeStyle = '#ffffff'
      ctx.lineWidth = baseStroke * 1.8
      ctx.stroke()

      drawLabelBadge(ctx, hoveredLineObj, pts, '#ffffff', true, baseStroke)
    }

    // 3. Draw Selected Line
    if (selectedLineObj) {
      const pts = getLinePolygon(selectedLineObj)

      drawPolygonPath(pts)
      ctx.fillStyle = 'rgba(99, 102, 241, 0.35)'
      ctx.fill()
      ctx.strokeStyle = '#6366f1'
      ctx.lineWidth = baseStroke * 2.6
      ctx.stroke()

      // Inner accent outline
      drawPolygonPath(pts)
      ctx.strokeStyle = '#ffffff'
      ctx.lineWidth = baseStroke * 1.0
      ctx.stroke()

      drawLabelBadge(ctx, selectedLineObj, pts, '#6366f1', true, baseStroke)
    }

    ctx.restore()
  }, [dims, photoLines, showBoxes, showLabels, selectedLineIndex, hoveredLineIndex])

  // Interactive Mouse Handlers on Canvas
  const handleCanvasMouseMove = (e) => {
    const canvas = canvasRef.current
    if (!canvas) return
    const rect = canvas.getBoundingClientRect()
    const clientX = e.clientX - rect.left
    const clientY = e.clientY - rect.top

    const { scaleX, scaleY } = dims
    if (scaleX <= 0 || scaleY <= 0) return

    const origX = clientX / scaleX
    const origY = clientY / scaleY

    // Find matching lines
    const matches = []
    for (const ln of photoLines) {
      const pts = getLinePolygon(ln)
      if (isPointInPolygon([origX, origY], pts)) {
        const xs = pts.map((p) => p[0])
        const ys = pts.map((p) => p[1])
        const area = (Math.max(...xs) - Math.min(...xs)) * (Math.max(...ys) - Math.min(...ys))
        matches.push({ line: ln, area })
      }
    }

    if (matches.length > 0) {
      // Pick smallest area (most specific detection)
      matches.sort((a, b) => a.area - b.area)
      const hit = matches[0].line
      setHoveredLineIndex(hit.index)
      setTooltip({
        visible: true,
        x: clientX,
        y: Math.max(clientY - 14, 12),
        line: hit,
      })
    } else {
      setHoveredLineIndex(null)
      setTooltip((t) => ({ ...t, visible: false }))
    }
  }

  const handleCanvasMouseLeave = () => {
    setHoveredLineIndex(null)
    setTooltip((t) => ({ ...t, visible: false }))
  }

  const handleCanvasClick = (e) => {
    const canvas = canvasRef.current
    if (!canvas) return
    const rect = canvas.getBoundingClientRect()
    const clientX = e.clientX - rect.left
    const clientY = e.clientY - rect.top

    const { scaleX, scaleY } = dims
    if (scaleX <= 0 || scaleY <= 0) return

    const origX = clientX / scaleX
    const origY = clientY / scaleY

    const matches = []
    for (const ln of photoLines) {
      const pts = getLinePolygon(ln)
      if (isPointInPolygon([origX, origY], pts)) {
        const xs = pts.map((p) => p[0])
        const ys = pts.map((p) => p[1])
        const area = (Math.max(...xs) - Math.min(...xs)) * (Math.max(...ys) - Math.min(...ys))
        matches.push({ line: ln, area })
      }
    }

    if (matches.length > 0) {
      matches.sort((a, b) => a.area - b.area)
      const line = matches[0].line
      setLocalSelectedLine(line.index)
      dispatch({
        type: 'show',
        imageIndex: line.image_index ?? 0,
        highlight: {
          lineIndices: [line.index],
          boxes: [],
          status: null,
          label: line.text,
        },
      })
      if (onSelectLine) onSelectLine(line)
    } else {
      setLocalSelectedLine(null)
      dispatch({
        type: 'show',
        imageIndex: currentPhotoIndex,
        highlight: null,
      })
    }
  }

  const handleChipClick = (chip) => {
    if (!chip.lineIndices.length) return
    const targetIdx = chip.lineIndices[0]
    const targetLine = (report?.ocr?.lines || []).find((ln) => ln.index === targetIdx)
    if (targetLine) {
      setLocalSelectedLine(targetIdx)
      dispatch({
        type: 'show',
        imageIndex: targetLine.image_index ?? 0,
        highlight: {
          lineIndices: chip.lineIndices,
          boxes: [],
          status: null,
          label: `${chip.label}: ${formatValue(chip.value)}`,
        },
      })
    }
  }

  const handleClearSelection = () => {
    setLocalSelectedLine(null)
    dispatch({
      type: 'show',
      imageIndex: currentPhotoIndex,
      highlight: null,
    })
  }

  // Active polygon data for debug display
  const activePolygon = activeLine ? getLinePolygon(activeLine) : null
  const ocrInputWidth = currentPhoto?.ocr_input_width || dims.naturalWidth
  const ocrInputHeight = currentPhoto?.ocr_input_height || dims.naturalHeight

  return (
    <section
      id="ocr-detection"
      className="rounded-2xl border border-slate-200 bg-white p-5 shadow-soft transition dark:border-slate-800 dark:bg-slate-900"
      aria-labelledby="ocr-detection-title"
    >
      {/* Top Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between border-b border-slate-100 pb-4 dark:border-slate-800">
        <div>
          <div className="flex items-center gap-2">
            <ScanSearch className="h-5 w-5 text-indigo-600 dark:text-indigo-400" aria-hidden />
            <h2 id="ocr-detection-title" className="text-lg font-semibold tracking-tight text-slate-900 dark:text-white">
              OCR Detection
            </h2>
          </div>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
            Detected text and bounding boxes from PaddleOCR
          </p>
        </div>

        {/* View Controls & Photo Tabs */}
        <div className="flex flex-wrap items-center gap-2">
          {images.length > 1 && (
            <div className="inline-flex rounded-xl bg-slate-100 p-1 dark:bg-slate-800" role="tablist" aria-label="Packet Photos">
              {images.map((im) => (
                <button
                  key={im.index}
                  type="button"
                  role="tab"
                  aria-selected={im.index === currentPhotoIndex}
                  onClick={() => dispatch({ type: 'show', imageIndex: im.index, highlight: state.viewer.highlight })}
                  className={clsx(
                    'rounded-lg px-2.5 py-1 text-xs font-semibold transition',
                    im.index === currentPhotoIndex
                      ? 'bg-white text-indigo-600 shadow-sm dark:bg-slate-700 dark:text-indigo-300'
                      : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white',
                  )}
                >
                  {im.side || `Photo ${im.index + 1}`}
                </button>
              ))}
            </div>
          )}

          <button
            type="button"
            onClick={() => setShowBoxes((v) => !v)}
            className={clsx(
              'inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium ring-1 transition ring-inset',
              showBoxes
                ? 'bg-indigo-50 text-indigo-700 ring-indigo-300 dark:bg-indigo-950/50 dark:text-indigo-300 dark:ring-indigo-800'
                : 'bg-slate-100 text-slate-600 ring-slate-200 dark:bg-slate-800 dark:text-slate-400 dark:ring-slate-700',
            )}
            title="Toggle OCR Bounding Boxes"
          >
            {showBoxes ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
            {showBoxes ? 'Boxes On' : 'Boxes Off'}
          </button>

          <button
            type="button"
            onClick={() => setShowLabels((v) => !v)}
            className={clsx(
              'inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium ring-1 transition ring-inset',
              showLabels
                ? 'bg-indigo-50 text-indigo-700 ring-indigo-300 dark:bg-indigo-950/50 dark:text-indigo-300 dark:ring-indigo-800'
                : 'bg-slate-100 text-slate-600 ring-slate-200 dark:bg-slate-800 dark:text-slate-400 dark:ring-slate-700',
            )}
            title="Show text labels directly on bounding boxes"
          >
            <Tag className="h-3.5 w-3.5" />
            {showLabels ? 'Labels On' : 'Labels Off'}
          </button>

          {/* Show OCR Coordinate Debug Toggle */}
          <button
            type="button"
            onClick={() => setShowDebug((v) => !v)}
            className={clsx(
              'inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium ring-1 transition ring-inset',
              showDebug
                ? 'bg-amber-50 text-amber-800 ring-amber-400 dark:bg-amber-950/60 dark:text-amber-300 dark:ring-amber-700'
                : 'bg-slate-100 text-slate-600 ring-slate-200 dark:bg-slate-800 dark:text-slate-400 dark:ring-slate-700',
            )}
            title="Toggle Developer OCR Coordinate Debug"
          >
            <Bug className="h-3.5 w-3.5" />
            {showDebug ? 'Debug On' : 'Show OCR Coordinate Debug'}
          </button>
        </div>
      </div>

      {/* Extracted Fields Fast Connector */}
      {extractedFieldChips.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            Click declaration to locate:
          </span>
          {extractedFieldChips.map((chip) => {
            const isChipSelected = chip.lineIndices.includes(selectedLineIndex)
            return (
              <button
                key={chip.name}
                type="button"
                onClick={() => handleChipClick(chip)}
                className={clsx(
                  'inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium transition ring-1 ring-inset',
                  isChipSelected
                    ? 'bg-indigo-600 text-white ring-indigo-600 shadow-sm dark:bg-indigo-500'
                    : 'bg-slate-100 text-slate-700 ring-slate-200 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:ring-slate-700 dark:hover:bg-slate-700',
                )}
              >
                <span>{chip.label}:</span>
                <span className="font-semibold">{formatValue(chip.value)}</span>
              </button>
            )
          })}
        </div>
      )}

      {/* Developer Debug Panel */}
      {showDebug && (
        <div className="mt-4 rounded-xl border border-amber-300 bg-amber-50/70 p-4 font-mono text-xs dark:border-amber-800/80 dark:bg-amber-950/40">
          <div className="flex items-center gap-2 font-bold text-amber-900 dark:text-amber-200">
            <Bug className="h-4 w-4 text-amber-600 dark:text-amber-400" />
            <span>OCR Coordinate Transformation Debug</span>
          </div>

          <div className="mt-3 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-slate-700 dark:text-slate-300">
            <div className="rounded-lg bg-white/80 p-2.5 dark:bg-slate-900/80 ring-1 ring-amber-200 dark:ring-amber-900/40">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 block">
                Original Image Size:
              </span>
              <span className="text-sm font-bold text-slate-900 dark:text-white">
                {dims.naturalWidth} × {dims.naturalHeight}
              </span>
            </div>

            <div className="rounded-lg bg-white/80 p-2.5 dark:bg-slate-900/80 ring-1 ring-amber-200 dark:ring-amber-900/40">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 block">
                OCR Input Size:
              </span>
              <span className="text-sm font-bold text-slate-900 dark:text-white">
                {ocrInputWidth} × {ocrInputHeight}
              </span>
            </div>

            <div className="rounded-lg bg-white/80 p-2.5 dark:bg-slate-900/80 ring-1 ring-amber-200 dark:ring-amber-900/40">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 block">
                Displayed Image Size:
              </span>
              <span className="text-sm font-bold text-slate-900 dark:text-white">
                {Math.round(dims.displayedWidth)} × {Math.round(dims.displayedHeight)}
              </span>
            </div>

            <div className="rounded-lg bg-white/80 p-2.5 dark:bg-slate-900/80 ring-1 ring-amber-200 dark:ring-amber-900/40">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 block">
                Scale (Display / Original):
              </span>
              <span className="text-sm font-bold text-indigo-600 dark:text-indigo-400">
                {dims.scaleX.toFixed(4)} (X) / {dims.scaleY.toFixed(4)} (Y)
              </span>
            </div>
          </div>

          {activeLine && activePolygon && (
            <div className="mt-3 rounded-lg bg-white/90 p-3 dark:bg-slate-900/90 ring-1 ring-amber-200 dark:ring-amber-900/40 space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="font-bold text-indigo-700 dark:text-indigo-300">
                  Detection #{activeLine.index}: “{activeLine.text}”
                </span>
                <span className="text-[11px] text-slate-500 dark:text-slate-400">
                  Confidence: {(activeLine.confidence * 100).toFixed(1)}%
                </span>
              </div>
              <div className="text-[11px] text-slate-600 dark:text-slate-300 break-all">
                <strong>Original Polygon Coordinates: </strong>
                {JSON.stringify(activePolygon)}
              </div>
              <div className="text-[11px] text-slate-600 dark:text-slate-300 break-all">
                <strong>Transformed Displayed Coordinates: </strong>
                {JSON.stringify(
                  activePolygon.map(([x, y]) => [
                    Math.round(x * dims.scaleX),
                    Math.round(y * dims.scaleY),
                  ])
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Main Image Visualization Canvas Container */}
      <div className="mt-4 flex flex-col items-center w-full">
        {/* Tight wrapper that exactly hugs the natural aspect-ratio image with zero letterbox offset */}
        <div
          ref={containerRef}
          className="relative inline-block overflow-hidden rounded-xl border border-slate-200/90 bg-slate-950/5 shadow-inner dark:border-slate-800 dark:bg-slate-950"
          style={{ maxWidth: '100%', width: 'fit-content' }}
        >
          {/* Original Uploaded Packet Image */}
          <img
            ref={imgRef}
            src={imageSrc(currentPhotoIndex)}
            alt={`${currentPhoto?.side || 'Original'} packet photo`}
            className="block max-w-full select-none"
            style={{
              maxHeight: '75vh',
              width: 'auto',
              height: 'auto',
              display: 'block',
              objectFit: 'contain',
            }}
            draggable={false}
            onLoad={handleImageLoad}
          />

          {/* HTML5 Canvas Overlay with dynamic scaling matching rendered image */}
          <canvas
            ref={canvasRef}
            className="absolute top-0 left-0 cursor-pointer select-none"
            style={{
              width: `${dims.displayedWidth}px`,
              height: `${dims.displayedHeight}px`,
            }}
            onClick={handleCanvasClick}
            onMouseMove={handleCanvasMouseMove}
            onMouseLeave={handleCanvasMouseLeave}
          />

          {/* Floating Hover Tooltip */}
          {tooltip.visible && tooltip.line && (
            <div
              className="pointer-events-none absolute z-30 max-w-xs -translate-x-1/2 -translate-y-full transform rounded-lg border border-slate-700/80 bg-slate-900/95 p-2 text-xs text-white shadow-xl backdrop-blur-sm"
              style={{
                left: `${tooltip.x}px`,
                top: `${tooltip.y}px`,
              }}
            >
              <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">Detected Text:</p>
              <p className="mt-0.5 font-medium text-slate-100 break-words">“{tooltip.line.text}”</p>
              <div className="mt-1 flex items-center justify-between border-t border-slate-700/60 pt-1 text-[11px]">
                <span className="text-slate-400">Confidence:</span>
                <span className={clsx('font-bold', getConfidenceTier(tooltip.line.confidence).textClass)}>
                  {Math.round(tooltip.line.confidence * 100)}%
                </span>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Active Selected Inspector Banner */}
      {activeLine && (
        <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between rounded-xl border border-indigo-200 bg-indigo-50/70 p-3.5 dark:border-indigo-900/60 dark:bg-indigo-950/30">
          <div className="flex items-start gap-2.5">
            <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-indigo-600 dark:text-indigo-400" aria-hidden />
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-indigo-800 dark:text-indigo-300">
                Selected OCR Detection
              </p>
              <p className="text-sm font-bold text-slate-900 dark:text-white break-words">
                Text: <span className="font-mono text-indigo-700 dark:text-indigo-300">“{activeLine.text}”</span>
              </p>
              <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600 dark:text-slate-300">
                <span>
                  Confidence:{' '}
                  <strong className={getConfidenceTier(activeLine.confidence).textClass}>
                    {Math.round(activeLine.confidence * 100)}%
                  </strong>
                </span>
                <span>
                  Source: <strong>PaddleOCR</strong>
                </span>
                {connectedField && (
                  <span className="inline-flex items-center gap-1 text-emerald-700 dark:text-emerald-400">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Matches field: <strong>{connectedField.label}</strong>
                  </span>
                )}
              </div>
            </div>
          </div>
          <button
            type="button"
            onClick={handleClearSelection}
            className="self-end sm:self-center inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-medium text-slate-600 hover:bg-slate-200/60 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <X className="h-3.5 w-3.5" />
            Clear
          </button>
        </div>
      )}

      {/* Summary Footer with Legend and Detection Count */}
      <div className="mt-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between border-t border-slate-100 pt-3 text-xs text-slate-600 dark:border-slate-800 dark:text-slate-400">
        <div className="flex items-center gap-3">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" />
            High (&ge;90%): <strong>{stats.high}</strong>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-amber-500" />
            Medium (70-89%): <strong>{stats.medium}</strong>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-rose-500" />
            Low (&lt;70%): <strong>{stats.low}</strong>
          </span>
        </div>

        <div className="flex items-center gap-2 text-slate-500 dark:text-slate-400">
          <Layers className="h-3.5 w-3.5" />
          <span>
            Total: <strong>{stats.total}</strong> detected lines
          </span>
          {stats.total > 0 && (
            <span>
              &bull; Avg: <strong>{stats.avgConfidence}%</strong>
            </span>
          )}
        </div>
      </div>
    </section>
  )
}
