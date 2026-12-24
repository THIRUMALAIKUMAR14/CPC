import { Camera, X } from 'lucide-react'
import { useCallback, useRef, useState } from 'react'
import Webcam from 'react-webcam'

async function shotToFile(dataUrl) {
  const blob = await (await fetch(dataUrl)).blob()
  return new File([blob], `camera-${new Date().toISOString().slice(11, 19).replace(/:/g, '')}.jpg`, {
    type: 'image/jpeg',
  })
}

/** Webcam modal; falls back to the device camera picker (<input capture>) when the webcam is unavailable. */
export default function CameraCapture({ open, onClose, onCapture }) {
  const cam = useRef(null)
  const picker = useRef(null)
  const [error, setError] = useState(null)
  const [count, setCount] = useState(0)

  const snap = useCallback(async () => {
    const shot = cam.current?.getScreenshot()
    if (!shot) return
    onCapture([await shotToFile(shot)])
    setCount((c) => c + 1)
  }, [onCapture])

  if (!open) return null
  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-label="Camera">
      <button type="button" aria-label="Close camera" className="animate-fade-in absolute inset-0 bg-slate-950/70" onClick={onClose} />
      <div className="animate-fade-in relative w-full max-w-2xl overflow-hidden rounded-2xl bg-white shadow-2xl dark:bg-slate-900">
        <header className="flex items-center justify-between border-b border-slate-200 px-5 py-3 dark:border-slate-800">
          <h2 className="font-semibold">Capture packet photos</h2>
          <button type="button" onClick={onClose} className="rounded-lg p-1.5 hover:bg-slate-100 dark:hover:bg-slate-800" aria-label="Close">
            <X className="h-5 w-5" />
          </button>
        </header>
        <div className="p-5">
          {error ? (
            <div className="flex flex-col items-center gap-3 rounded-xl bg-slate-50 p-6 text-center dark:bg-slate-800/60">
              <p className="text-sm text-slate-600 dark:text-slate-300">Webcam unavailable ({error}).</p>
              <button
                type="button"
                onClick={() => picker.current?.click()}
                className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-500"
              >
                <Camera className="h-4 w-4" aria-hidden /> Open device camera
              </button>
            </div>
          ) : (
            <Webcam
              ref={cam}
              audio={false}
              screenshotFormat="image/jpeg"
              screenshotQuality={0.95}
              videoConstraints={{ facingMode: 'environment', width: { ideal: 1920 }, height: { ideal: 1080 } }}
              onUserMediaError={(e) => setError(e?.message || e?.name || 'permission denied')}
              className="aspect-video w-full rounded-xl bg-black object-contain"
            />
          )}
          <input
            ref={picker}
            type="file"
            accept="image/*"
            capture="environment"
            className="hidden"
            onChange={(e) => {
              onCapture([...(e.target.files || [])])
              e.target.value = ''
              onClose()
            }}
          />
        </div>
        <footer className="flex items-center justify-between gap-3 border-t border-slate-200 px-5 py-3 dark:border-slate-800">
          <p className="text-xs text-slate-500">{count ? `${count} photo${count > 1 ? 's' : ''} added` : 'Hold the packet flat, fill the frame, avoid glare.'}</p>
          <div className="flex gap-2">
            <button type="button" onClick={onClose} className="rounded-lg px-3 py-2 text-sm font-medium hover:bg-slate-100 dark:hover:bg-slate-800">
              Done
            </button>
            {!error && (
              <button
                type="button"
                onClick={snap}
                className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-500"
              >
                <Camera className="h-4 w-4" aria-hidden /> Capture
              </button>
            )}
          </div>
        </footer>
      </div>
    </div>
  )
}
