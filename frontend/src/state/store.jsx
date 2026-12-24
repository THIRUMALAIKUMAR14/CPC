// One store for the uploaded photos (File + preview URL), the report and the image viewer, so the
// local thumbnails carry over from the upload screen to the results screen without re-downloading.
import { useCallback, useEffect, useMemo, useReducer, useRef } from 'react'
import { StoreContext } from './context.js'
import { imageUrl } from '../api.js'
import { defaultSide } from '../lib/format.js'


const initial = {
  images: [], // [{ id, file, url, name, size, side }]
  primaryId: null,
  phase: 'upload', // 'upload' | 'analyzing' | 'results'
  step: 0, // analysing stepper: 1 upload, 2 OCR, 3 rules
  report: null,
  previousReport: null,
  activeView: 'new', // 'new' | 'previous'
  analyzedIds: [], // local image ids in report order (report.images[i] <-> analyzedIds[i])
  viewer: { imageIndex: 0, highlight: null }, // highlight: { lineIndices, bboxes, status, label }
}

let nextId = 1

function reducer(state, action) {
  switch (action.type) {
    case 'add': {
      const added = action.files.map((file, i) => ({
        id: `img-${nextId++}`,
        file,
        url: URL.createObjectURL(file),
        name: file.name,
        size: file.size,
        side: defaultSide(state.images.length + i),
      }))
      const images = [...state.images, ...added]
      return { ...state, images, primaryId: state.primaryId ?? images[0]?.id ?? null }
    }
    case 'remove': {
      const images = state.images.filter((im) => im.id !== action.id)
      const primaryId = state.primaryId === action.id ? (images[0]?.id ?? null) : state.primaryId
      return { ...state, images, primaryId }
    }
    case 'side':
      return { ...state, images: state.images.map((im) => (im.id === action.id ? { ...im, side: action.side } : im)) }
    case 'primary':
      return { ...state, primaryId: action.id }
    case 'start':
      return { ...state, phase: 'analyzing', step: 1 }
    case 'step':
      return { ...state, step: Math.max(state.step, action.step) }
    case 'fail':
      return { ...state, phase: 'upload', step: 0 }
    case 'rescan':
      return {
        ...state,
        previousReport: state.report,
        report: null,
        phase: 'upload',
        step: 0,
        images: [],
        primaryId: null,
        activeView: 'new',
      }
    case 'activeView':
      return {
        ...state,
        activeView: action.view,
      }
    case 'done':
      return {
        ...state,
        phase: 'results',
        step: 0,
        report: action.report,
        activeView: 'new',
        analyzedIds: action.analyzedIds ?? state.analyzedIds,
        viewer: { imageIndex: 0, highlight: null },
      }
    case 'report':
      return { ...state, report: action.report }
    case 'show':
      return { ...state, viewer: { imageIndex: action.imageIndex ?? state.viewer.imageIndex, highlight: action.highlight ?? null } }
    case 'reset':
      return { ...initial }
    default:
      return state
  }
}

export function StoreProvider({ children }) {
  const [state, dispatch] = useReducer(reducer, initial)
  const imagesRef = useRef(state.images)
  useEffect(() => {
    imagesRef.current = state.images
  }, [state.images])
  // revoke every preview URL when the app unmounts
  useEffect(() => () => imagesRef.current.forEach((im) => URL.revokeObjectURL(im.url)), [])

  const addFiles = useCallback((files) => dispatch({ type: 'add', files }), [])
  const removeImage = useCallback((id) => {
    const im = imagesRef.current.find((x) => x.id === id)
    if (im) URL.revokeObjectURL(im.url)
    dispatch({ type: 'remove', id })
  }, [])
  const reset = useCallback(() => {
    imagesRef.current.forEach((im) => URL.revokeObjectURL(im.url))
    dispatch({ type: 'reset' })
    const url = new URL(window.location.href)
    url.searchParams.delete('analysis')
    window.history.replaceState(null, '', url)
  }, [])
  const setReport = useCallback((report, analyzedIds) => {
    dispatch({ type: 'done', report, analyzedIds })
    const url = new URL(window.location.href)
    url.searchParams.set('analysis', report.analysis_id)
    window.history.replaceState(null, '', url)
  }, [])

  /** Photos in upload order with the primary first (the order sent to the backend). */
  const orderedImages = useMemo(() => {
    const p = state.images.find((im) => im.id === state.primaryId)
    return p ? [p, ...state.images.filter((im) => im.id !== p.id)] : state.images
  }, [state.images, state.primaryId])

  /** Source of report image i: the local preview if we still have it, else the stored copy on the server. */
  const imageSrc = useCallback(
    (i) => {
      if (state.report) {
        return imageUrl(state.report.analysis_id, i)
      }
      const local = state.images.find((im) => im.id === state.analyzedIds[i])
      return local?.url ?? null
    },
    [state.images, state.analyzedIds, state.report],
  )

  const startRescan = useCallback(() => {
    imagesRef.current.forEach((im) => URL.revokeObjectURL(im.url))
    dispatch({ type: 'rescan' })
  }, [])

  const setActiveView = useCallback((view) => {
    dispatch({ type: 'activeView', view })
  }, [])

  const value = useMemo(
    () => ({ state, dispatch, addFiles, removeImage, reset, setReport, orderedImages, imageSrc, startRescan, setActiveView }),
    [state, addFiles, removeImage, reset, setReport, orderedImages, imageSrc, startRescan, setActiveView],
  )
  return <StoreContext.Provider value={value}>{children}</StoreContext.Provider>
}
