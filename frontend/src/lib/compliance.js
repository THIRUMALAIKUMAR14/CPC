/**
 * Calculates the dynamic Preliminary Compliance Score from rule engine results.
 *
 * Scoring conditions:
 * - DETECTED: 1.0 point
 * - MISSING: 0.0 points
 * - REVIEW_REQUIRED: 0.5 points
 * - OCR_UNCERTAIN: 0.5 points
 * - NOT_APPLICABLE: excluded from applicable denominator and score
 *
 * Formula:
 *   applicable = DETECTED + MISSING + REVIEW_REQUIRED + OCR_UNCERTAIN
 *   score_points = (DETECTED * 1) + (REVIEW_REQUIRED * 0.5) + (OCR_UNCERTAIN * 0.5) + (MISSING * 0)
 *   compliance_score = (score_points / applicable) * 100
 */
export function computeComplianceScore(counts) {
  const detected = counts?.DETECTED ?? 0
  const missing = counts?.MISSING ?? 0
  const reviewRequired = counts?.REVIEW_REQUIRED ?? 0
  const ocrUncertain = counts?.OCR_UNCERTAIN ?? 0
  const notApplicable = counts?.NOT_APPLICABLE ?? 0

  const applicable = detected + missing + reviewRequired + ocrUncertain

  if (applicable === 0) {
    return {
      score: null,
      formatted: 'N/A',
      applicable: 0,
      detected,
      missing,
      reviewRequired,
      ocrUncertain,
      notApplicable,
      scorePoints: 0,
    }
  }

  // Scoring: DETECTED = 1.0, REVIEW_REQUIRED = 0.5, OCR_UNCERTAIN = 0.5, MISSING = 0.0
  const scorePoints = detected * 1.0 + reviewRequired * 0.5 + ocrUncertain * 0.5
  const rawScore = (scorePoints / applicable) * 100
  const rounded = Math.round(rawScore * 10) / 10
  const formatted = Number.isInteger(rounded) ? `${rounded}` : rounded.toFixed(1)

  return {
    score: rounded,
    formatted,
    applicable,
    detected,
    missing,
    reviewRequired,
    ocrUncertain,
    notApplicable,
    scorePoints,
  }
}
