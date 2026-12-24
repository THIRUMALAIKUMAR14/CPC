import axios from 'axios'

export const API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/+$/, '')

const client = axios.create({ baseURL: `${API_URL}/api`, timeout: 300000, withCredentials: true })

// Request interceptor to attach JWT token if present in localStorage
client.interceptors.request.use((config) => {
  const token = localStorage.getItem('cpc_auth_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

export function errorMessage(err) {
  const detail = err?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (detail?.message) {
    const errors = Array.isArray(detail.errors) && detail.errors.length ? `: ${detail.errors.join('; ')}` : ''
    return `${detail.message}${errors}`
  }
  if (err?.code === 'ERR_NETWORK') return `Cannot reach the backend at ${API_URL}. Is it running?`
  return err?.message || 'Unexpected error'
}

// Health & Rules
export const getHealth = () => client.get('/health').then((r) => r.data)
export const getRules = () => client.get('/rules').then((r) => r.data)
export const getAnalysis = (analysisId) => client.get(`/analysis/${analysisId}`).then((r) => r.data)

// Quality Check
export function checkQuality(file) {
  const form = new FormData()
  form.append('file', file)
  return client.post('/quality-check', form).then((r) => r.data)
}

// Screening Analysis
export function analyze(images, facts, { onUploadProgress, onUploaded, screening_type, draft_name, label_version, product_name, notes, batch_id } = {}) {
  const form = new FormData()
  images.forEach(({ file }) => form.append('files', file))
  form.append('sides', JSON.stringify(images.map((i) => i.side)))
  if (facts && Object.keys(facts).length) form.append('facts', JSON.stringify(facts))
  if (screening_type) form.append('screening_type', screening_type)
  if (draft_name) form.append('draft_name', draft_name)
  if (label_version) form.append('label_version', label_version)
  if (product_name) form.append('product_name', product_name)
  if (notes) form.append('notes', notes)
  if (batch_id) form.append('batch_id', batch_id)

  let uploaded = false
  return client
    .post('/analyze', form, {
      onUploadProgress: (e) => {
        onUploadProgress?.(e.total ? e.loaded / e.total : 0)
        if (!uploaded && e.total && e.loaded >= e.total) {
          uploaded = true
          onUploaded?.()
        }
      },
    })
    .then((r) => r.data)
}

// Bulk Screening
export function bulkAnalyze(files, facts, batchName, { onUploadProgress } = {}) {
  const form = new FormData()
  files.forEach((file) => form.append('files', file))
  if (facts && Object.keys(facts).length) form.append('facts', JSON.stringify(facts))
  if (batchName) form.append('batch_name', batchName)

  return client
    .post('/bulk-analyze', form, {
      onUploadProgress: (e) => {
        onUploadProgress?.(e.total ? e.loaded / e.total : 0)
      },
    })
    .then((r) => r.data)
}

export const getBatches = () => client.get('/batches').then((r) => r.data)
export const getBatchById = (batchId) => client.get(`/batches/${batchId}`).then((r) => r.data)

export const reevaluate = (analysisId, facts, fieldOverrides) =>
  client
    .post('/reevaluate', { analysis_id: analysisId, facts, field_overrides: fieldOverrides })
    .then((r) => r.data)

export const imageUrl = (analysisId, index = 0) =>
  `${API_URL}/api/analysis/${analysisId}/image${index ? `?index=${index}` : ''}`
export const pdfUrl = (analysisId) => `${API_URL}/api/report/${analysisId}/pdf`

// --- Authentication Endpoints ---
export const login = (data) => client.post('/auth/login', data).then((r) => r.data)
export const signup = (data) => client.post('/auth/signup', data).then((r) => r.data)
export const logout = () => client.post('/auth/logout').then((r) => r.data)
export const getMe = () => client.get('/auth/me').then((r) => r.data)

// --- Admin Endpoints ---
export const getAdminUsers = (params) => client.get('/admin/users', { params }).then((r) => r.data)
export const updateAdminUserStatus = (userId, status) =>
  client.patch(`/admin/users/${userId}/status`, { status }).then((r) => r.data)
export const updateAdminUserRole = (userId, role) =>
  client.patch(`/admin/users/${userId}/role`, { role }).then((r) => r.data)
export const getAdminStats = () => client.get('/admin/stats').then((r) => r.data)

// --- Scans History Endpoints ---
export const getScans = (params) => client.get('/scans', { params }).then((r) => r.data)
export const getScanById = (scanId) => client.get(`/scans/${scanId}`).then((r) => r.data)
export const persistScan = (scanId) => client.post(`/scans/${scanId}/persist`).then((r) => r.data)
export const updateScanNotes = (scanId, payload) => client.patch(`/scans/${scanId}/notes`, payload).then((r) => r.data)
export const compareScans = (scanId1, scanId2) => client.get(`/scans/compare/${scanId1}/${scanId2}`).then((r) => r.data)

