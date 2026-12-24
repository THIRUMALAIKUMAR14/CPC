/**
 * Where a rule's evidence sits: which photo and which boxes (in that photo's own pixel coordinates).
 * OCR-line evidence maps through report.ocr.lines (each line carries image_index); evidence that only
 * has a bbox (visual detectors such as the colour dot) belongs to the primary photo.
 */
export function evidenceTarget(result, report) {
  const byIndex = new Map(report.ocr.lines.map((ln) => [ln.index, ln]))
  const lineIndices = []
  const boxes = []
  for (const e of result.evidence || []) {
    if (e.line_indices?.length) {
      for (const i of e.line_indices) if (byIndex.has(i)) lineIndices.push(i)
    } else if (e.bbox) {
      boxes.push({ imageIndex: 0, bbox: e.bbox })
    }
  }
  const first = lineIndices.length ? byIndex.get(lineIndices[0]).image_index ?? 0 : boxes[0]?.imageIndex
  if (first === undefined) return null
  return { imageIndex: first, lineIndices, boxes }
}

/** Boxes to draw on photo `imageIndex` for a highlight. */
export function highlightBoxes(highlight, imageIndex, lines) {
  if (!highlight) return []
  const set = new Set(highlight.lineIndices || [])
  const fromLines = lines.filter((ln) => set.has(ln.index) && (ln.image_index ?? 0) === imageIndex).map((ln) => ln.bbox)
  const direct = (highlight.boxes || []).filter((b) => b.imageIndex === imageIndex).map((b) => b.bbox)
  return [...fromLines, ...direct]
}
