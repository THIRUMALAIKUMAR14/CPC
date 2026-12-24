// Single source of truth for status labels, colours, icons and captions.
import { AlertTriangle, CheckCircle2, MinusCircle, ScanSearch, XCircle } from 'lucide-react'

export const BOARD_STATUSES = ['DETECTED', 'MISSING', 'REVIEW_REQUIRED', 'OCR_UNCERTAIN']
export const ALL_STATUSES = [...BOARD_STATUSES, 'NOT_APPLICABLE']

export const STATUS = {
  DETECTED: {
    label: 'Detected',
    icon: CheckCircle2,
    caption: 'Declarations found on the packet',
    empty: { title: 'Nothing detected yet', text: 'No declaration passed its checks.' },
    hex: '#059669',
    text: 'text-emerald-700 dark:text-emerald-300',
    tint: 'bg-emerald-50 dark:bg-emerald-950/40',
    border: 'border-t-emerald-500',
    bar: 'bg-emerald-500',
    badge: 'bg-emerald-100 text-emerald-800 ring-emerald-600/25 dark:bg-emerald-900/50 dark:text-emerald-200',
    solid: 'bg-emerald-600 text-white',
    ring: 'ring-emerald-500/40',
  },
  MISSING: {
    label: 'Missing',
    icon: XCircle,
    caption: 'Required but not found',
    empty: { title: 'Nothing missing 🎉', text: 'Every applicable declaration was found.' },
    hex: '#e11d48',
    text: 'text-rose-700 dark:text-rose-300',
    tint: 'bg-rose-50 dark:bg-rose-950/40',
    border: 'border-t-rose-500',
    bar: 'bg-rose-500',
    badge: 'bg-rose-100 text-rose-800 ring-rose-600/25 dark:bg-rose-900/50 dark:text-rose-200',
    solid: 'bg-rose-600 text-white',
    ring: 'ring-rose-500/40',
  },
  REVIEW_REQUIRED: {
    label: 'Review required',
    icon: AlertTriangle,
    caption: 'Found but needs a check, or needs human/visual check',
    empty: { title: 'Nothing to review', text: 'No item needs a human check.' },
    hex: '#d97706',
    text: 'text-amber-700 dark:text-amber-300',
    tint: 'bg-amber-50 dark:bg-amber-950/40',
    border: 'border-t-amber-500',
    bar: 'bg-amber-500',
    badge: 'bg-amber-100 text-amber-900 ring-amber-600/25 dark:bg-amber-900/50 dark:text-amber-200',
    solid: 'bg-amber-500 text-white',
    ring: 'ring-amber-500/40',
  },
  OCR_UNCERTAIN: {
    label: 'OCR uncertain',
    icon: ScanSearch,
    caption: 'Text unclear — retake a sharper photo',
    empty: { title: 'All text read clearly', text: 'No declaration was hard to read.' },
    hex: '#7c3aed',
    text: 'text-violet-700 dark:text-violet-300',
    tint: 'bg-violet-50 dark:bg-violet-950/40',
    border: 'border-t-violet-500',
    bar: 'bg-violet-500',
    badge: 'bg-violet-100 text-violet-800 ring-violet-600/25 dark:bg-violet-900/50 dark:text-violet-200',
    solid: 'bg-violet-600 text-white',
    ring: 'ring-violet-500/40',
  },
  NOT_APPLICABLE: {
    label: 'Not applicable',
    icon: MinusCircle,
    caption: 'Rule does not apply to this packet',
    empty: { title: '', text: '' },
    hex: '#64748b',
    text: 'text-slate-600 dark:text-slate-400',
    tint: 'bg-slate-50 dark:bg-slate-900',
    border: 'border-t-slate-400',
    bar: 'bg-slate-400',
    badge: 'bg-slate-100 text-slate-700 ring-slate-500/20 dark:bg-slate-800 dark:text-slate-300',
    solid: 'bg-slate-600 text-white',
    ring: 'ring-slate-500/40',
  },
}

/** Rules needing human or visual judgement (never DETECTED automatically). */
export const isVisualOrManual = (r) =>
  r.check_mode === 'manual' || r.validation_type === 'visual_check' || r.validation_type === 'manual_review'

/** Global exemption (Rule 26) or Chapter II exclusion (Rule 3) that made every rule not applicable. */
export function exemptionFlag(report) {
  const allNA = report.results.every((r) => r.status === "NOT_APPLICABLE")
  if (!allNA) return null
  return report.global_flags.find((g) => g.level === "info" && /^R(26|3)/.test(g.id)) ?? null
}

/** Overall verdict for the headline banner (derived from summary counts + image quality). */
export function headline(report) {
  const c = report.summary.counts
  const q = report.image_quality
  const unclear = q.unclear_photos?.length ? ` ${q.unclear_photos.length} of ${q.photos_total} photos are unclear: ${q.unclear_photos.join(", ")}.` : ""
  const exempt = exemptionFlag(report)
  if (exempt)
    return {
      tone: "EXEMPT",
      title: "No label rules apply to this packet",
      text: `Decided by an exemption (${exempt.id.replace("_", "(").replace(/$/, ")")}). Check the category if this is wrong.`,
    }
  // "Low image quality" only when every photo with text is poor (the backend combines this); one unclear photo
  // out of several only adds a note
  if (q.quality === "poor")
    return { tone: "OCR_UNCERTAIN", title: "Low image quality", text: `Retake the photos closer, in good light, to get a reliable result.${unclear}` }
  if (c.MISSING > 0)
    return {
      tone: "MISSING",
      title: `${c.MISSING} required declaration${c.MISSING === 1 ? "" : "s"} missing`,
      text: `Some mandatory declarations were not found on the photos.${unclear}`,
    }
  if (c.OCR_UNCERTAIN > 0)
    return {
      tone: "OCR_UNCERTAIN",
      title: `${c.OCR_UNCERTAIN} item${c.OCR_UNCERTAIN === 1 ? "" : "s"} hard to read`,
      text: `Retake those areas closer, in good light.${unclear}`,
    }
  if (c.REVIEW_REQUIRED > 0)
    return {
      tone: "REVIEW_REQUIRED",
      title: `${c.REVIEW_REQUIRED} item${c.REVIEW_REQUIRED === 1 ? "" : "s"} need review`,
      text: `Nothing is missing; some declarations need a human or visual check.${unclear}`,
    }
  return { tone: "DETECTED", title: "All checked declarations found", text: `No issues detected on the photos.${unclear}` }
}
