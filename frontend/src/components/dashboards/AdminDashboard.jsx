import { useEffect, useState, useCallback } from 'react'
import {
  Activity,
  AlertTriangle,
  Check,
  CheckCircle,
  Database,
  Eye,
  Filter,
  Lock,
  RefreshCw,
  Search,
  Settings,
  Shield,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
  UserMinus,
  Users,
  XCircle,
} from 'lucide-react'
import * as api from '../../api.js'
import ScanHistoryView from './ScanHistoryView.jsx'

export default function AdminDashboard({ health, onOpenScan }) {
  const [activeTab, setActiveTab] = useState('overview') // 'overview' | 'users' | 'scans' | 'settings'
  const [stats, setStats] = useState(null)
  const [users, setUsers] = useState([])
  const [loadingUsers, setLoadingUsers] = useState(false)
  const [loadingStats, setLoadingStats] = useState(true)
  const [userSearch, setUserSearch] = useState('')
  const [roleFilter, setRoleFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [actionMessage, setActionMessage] = useState(null)

  const fetchStats = useCallback(async () => {
    setLoadingStats(true)
    try {
      const data = await api.getAdminStats()
      setStats(data)
    } catch (err) {
      console.warn('Failed to fetch admin stats:', err)
    } finally {
      setLoadingStats(false)
    }
  }, [])

  const fetchUsers = useCallback(async () => {
    setLoadingUsers(true)
    try {
      const data = await api.getAdminUsers({
        role: roleFilter || undefined,
        status: statusFilter || undefined,
        search: userSearch.trim() || undefined,
      })
      setUsers(data)
    } catch (err) {
      console.warn('Failed to fetch users:', err)
    } finally {
      setLoadingUsers(false)
    }
  }, [roleFilter, statusFilter, userSearch])

  useEffect(() => {
    fetchStats()
    fetchUsers()
  }, [fetchStats, fetchUsers])

  const handleStatusChange = async (userId, newStatus) => {
    try {
      await api.updateAdminUserStatus(userId, newStatus)
      setActionMessage({ type: 'success', text: `User status changed to ${newStatus}.` })
      fetchUsers()
      fetchStats()
    } catch (err) {
      setActionMessage({ type: 'error', text: api.errorMessage(err) })
    }
  }

  const handleRoleChange = async (userId, newRole) => {
    try {
      await api.updateAdminUserRole(userId, newRole)
      setActionMessage({ type: 'success', text: `User role changed to ${newRole}.` })
      fetchUsers()
      fetchStats()
    } catch (err) {
      setActionMessage({ type: 'error', text: api.errorMessage(err) })
    }
  }

  return (
    <div className="mx-auto flex w-full max-w-[1600px] flex-col gap-6 px-4 py-6 sm:px-6">
      {/* Navigation Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200/80 pb-3 dark:border-slate-800">
        <div className="flex items-center gap-2">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-purple-700 text-white shadow-soft dark:bg-purple-600">
            <Shield className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-bold text-slate-900 dark:text-white">Admin Control Console</h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              System governance, user authorization & compliance audit logs
            </p>
          </div>
        </div>

        <nav className="flex space-x-1 rounded-xl bg-slate-100 p-1 dark:bg-slate-900">
          {[
            { id: 'overview', label: 'Overview', icon: Activity },
            {
              id: 'users',
              label: 'User Management',
              icon: Users,
              badge: stats?.users?.pending_officers,
            },
            { id: 'scans', label: 'Scan Activity', icon: Eye },
            { id: 'settings', label: 'Settings', icon: Settings },
          ].map((tab) => {
            const Icon = tab.icon
            const active = activeTab === tab.id
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => {
                  setActiveTab(tab.id)
                  setActionMessage(null)
                }}
                className={`flex items-center gap-2 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                  active
                    ? 'bg-white text-indigo-700 shadow-sm dark:bg-slate-800 dark:text-indigo-400'
                    : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white'
                }`}
              >
                <Icon className="h-4 w-4" />
                <span>{tab.label}</span>
                {tab.badge > 0 && (
                  <span className="rounded-full bg-amber-500 px-1.5 py-0.2 text-[10px] font-bold text-white">
                    {tab.badge}
                  </span>
                )}
              </button>
            )
          })}
        </nav>
      </div>

      {actionMessage && (
        <div
          className={`rounded-xl p-3 text-xs font-semibold flex items-center justify-between ${
            actionMessage.type === 'success'
              ? 'bg-emerald-50 text-emerald-800 border border-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-300 dark:border-emerald-900'
              : 'bg-rose-50 text-rose-800 border border-rose-200 dark:bg-rose-950/40 dark:text-rose-300 dark:border-rose-900'
          }`}
        >
          <span>{actionMessage.text}</span>
          <button type="button" onClick={() => setActionMessage(null)} className="text-slate-400 hover:text-slate-600">
            ×
          </button>
        </div>
      )}

      {/* --- OVERVIEW TAB --- */}
      {activeTab === 'overview' && (
        <div className="space-y-6">
          {/* Top KPI Cards */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <div className="flex items-center justify-between text-slate-500 dark:text-slate-400">
                <span className="text-xs font-semibold uppercase tracking-wider">Total Users</span>
                <Users className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
              </div>
              <div className="mt-3 text-2xl font-bold text-slate-900 dark:text-white">
                {stats?.users?.total ?? '—'}
              </div>
              <div className="mt-1 text-xs text-emerald-600 font-medium">
                {stats?.users?.active ?? 0} active accounts
              </div>
            </div>

            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <div className="flex items-center justify-between text-slate-500 dark:text-slate-400">
                <span className="text-xs font-semibold uppercase tracking-wider">Pending Officers</span>
                <ShieldAlert className="h-4 w-4 text-amber-500" />
              </div>
              <div className="mt-3 text-2xl font-bold text-slate-900 dark:text-white">
                {stats?.users?.pending_officers ?? '—'}
              </div>
              <div className="mt-1 text-xs text-amber-600 font-medium">
                {stats?.users?.pending_officers > 0 ? 'Requires admin approval' : 'All officers verified'}
              </div>
            </div>

            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <div className="flex items-center justify-between text-slate-500 dark:text-slate-400">
                <span className="text-xs font-semibold uppercase tracking-wider">Total Scans Conducted</span>
                <Eye className="h-4 w-4 text-emerald-600" />
              </div>
              <div className="mt-3 text-2xl font-bold text-slate-900 dark:text-white">
                {stats?.scans?.total ?? '—'}
              </div>
              <div className="mt-1 text-xs text-slate-500">Persistent in MongoDB</div>
            </div>

            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <div className="flex items-center justify-between text-slate-500 dark:text-slate-400">
                <span className="text-xs font-semibold uppercase tracking-wider">Rules In-Force</span>
                <ShieldCheck className="h-4 w-4 text-blue-600" />
              </div>
              <div className="mt-3 text-2xl font-bold text-slate-900 dark:text-white">49</div>
              <div className="mt-1 text-xs text-slate-500">GSR 226(E) 2011 Metrology</div>
            </div>
          </div>

          {/* Quick Pending Officer Banner */}
          {stats?.users?.pending_officers > 0 && (
            <div className="flex items-center justify-between rounded-2xl border border-amber-300 bg-amber-50 p-4 dark:border-amber-900 dark:bg-amber-950/40">
              <div className="flex items-center gap-3">
                <ShieldAlert className="h-5 w-5 text-amber-600 shrink-0" />
                <div>
                  <p className="text-sm font-bold text-amber-950 dark:text-amber-200">
                    {stats.users.pending_officers} Officer Application(s) Awaiting Verification
                  </p>
                  <p className="text-xs text-amber-800 dark:text-amber-300">
                    Review and authorize inspector credentials to enable official label enforcement access.
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => {
                  setStatusFilter('pending')
                  setRoleFilter('officer')
                  setActiveTab('users')
                }}
                className="rounded-xl bg-amber-600 px-3.5 py-1.5 text-xs font-bold text-white shadow-sm hover:bg-amber-500"
              >
                Review Now
              </button>
            </div>
          )}

          {/* Role Breakdown Grid */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
            {[
              { role: 'Admin', count: stats?.users?.roles?.admin || 0, desc: 'System governance' },
              { role: 'Officer / Inspector', count: stats?.users?.roles?.officer || 0, desc: 'Field inspections' },
              { role: 'Manufacturer', count: stats?.users?.roles?.manufacturer || 0, desc: 'Packer / Importers' },
              { role: 'Retailer', count: stats?.users?.roles?.retailer || 0, desc: 'Shelf verification' },
            ].map((item) => (
              <div
                key={item.role}
                className="rounded-xl border border-slate-200 bg-slate-50/60 p-4 dark:border-slate-800 dark:bg-slate-900/40"
              >
                <div className="text-xs font-semibold text-slate-500 dark:text-slate-400">{item.role}</div>
                <div className="mt-1 text-xl font-bold text-slate-900 dark:text-white">{item.count}</div>
                <div className="mt-0.5 text-[11px] text-slate-400">{item.desc}</div>
              </div>
            ))}
          </div>

          {/* Quick System Scans */}
          <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <h3 className="text-base font-bold text-slate-900 dark:text-white">Recent System Screening Activity</h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">Latest scans recorded across all users</p>
            <div className="mt-4">
              <ScanHistoryView onOpenScan={onOpenScan} title="" subtitle="" />
            </div>
          </div>
        </div>
      )}

      {/* --- USER MANAGEMENT TAB --- */}
      {activeTab === 'users' && (
        <div className="space-y-4">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="text-lg font-bold text-slate-900 dark:text-white">User Accounts & Access Control</h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Authorize officer accounts, manage roles, and toggle account activation status
              </p>
            </div>
            <button
              type="button"
              onClick={fetchUsers}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 shadow-sm hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loadingUsers ? 'animate-spin' : ''}`} />
              Refresh
            </button>
          </div>

          {/* Filters */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input
                type="text"
                value={userSearch}
                onChange={(e) => setUserSearch(e.target.value)}
                placeholder="Search user name, email, organization..."
                className="w-full rounded-xl border border-slate-200 bg-white py-2 pl-9 pr-3 text-xs text-slate-900 focus:border-indigo-600 focus:outline-none focus:ring-2 focus:ring-indigo-600/20 dark:border-slate-800 dark:bg-slate-900 dark:text-white"
              />
            </div>
            <div>
              <select
                value={roleFilter}
                onChange={(e) => setRoleFilter(e.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-white py-2 px-3 text-xs text-slate-900 focus:border-indigo-600 focus:outline-none focus:ring-2 focus:ring-indigo-600/20 dark:border-slate-800 dark:bg-slate-900 dark:text-white"
              >
                <option value="">All Roles</option>
                <option value="admin">Admin</option>
                <option value="officer">Legal Metrology Officer</option>
                <option value="manufacturer">Manufacturer / Importer</option>
                <option value="retailer">Retailer</option>
              </select>
            </div>
            <div>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-white py-2 px-3 text-xs text-slate-900 focus:border-indigo-600 focus:outline-none focus:ring-2 focus:ring-indigo-600/20 dark:border-slate-800 dark:bg-slate-900 dark:text-white"
              >
                <option value="">All Statuses</option>
                <option value="active">Active</option>
                <option value="pending">Pending Approval</option>
                <option value="disabled">Disabled / Deactivated</option>
              </select>
            </div>
          </div>

          {/* Users Table */}
          <div className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs text-slate-600 dark:text-slate-300">
                <thead className="bg-slate-50 uppercase tracking-wider text-slate-500 dark:bg-slate-800/60 dark:text-slate-400">
                  <tr>
                    <th className="px-5 py-3.5 font-semibold">User Details</th>
                    <th className="px-4 py-3.5 font-semibold">Organization / Phone</th>
                    <th className="px-4 py-3.5 font-semibold">Assigned Role</th>
                    <th className="px-4 py-3.5 font-semibold">Account Status</th>
                    <th className="px-4 py-3.5 font-semibold">Created / Last Login</th>
                    <th className="px-5 py-3.5 text-right font-semibold">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
                  {users.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="py-8 text-center text-slate-400">
                        No users match the criteria.
                      </td>
                    </tr>
                  ) : (
                    users.map((u) => {
                      const isPending = u.account_status === 'pending'
                      const isActive = u.account_status === 'active'
                      return (
                        <tr key={u.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40 transition">
                          <td className="px-5 py-3.5">
                            <div className="font-bold text-slate-900 dark:text-white">{u.name}</div>
                            <div className="text-slate-500 font-mono text-[11px]">{u.email}</div>
                          </td>
                          <td className="px-4 py-3.5">
                            <div className="text-slate-800 dark:text-slate-200">
                              {u.organization_name || 'Individual'}
                            </div>
                            {u.phone && <div className="text-slate-400 text-[11px]">{u.phone}</div>}
                          </td>
                          <td className="px-4 py-3.5">
                            <select
                              value={u.role}
                              onChange={(e) => handleRoleChange(u.id, e.target.value)}
                              className="rounded-lg border border-slate-200 bg-white py-1 px-2 text-xs font-semibold text-slate-800 focus:outline-none focus:ring-1 focus:ring-indigo-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
                            >
                              <option value="admin">Admin</option>
                              <option value="officer">Officer / Inspector</option>
                              <option value="manufacturer">Manufacturer</option>
                              <option value="retailer">Retailer</option>
                            </select>
                          </td>
                          <td className="px-4 py-3.5">
                            {isPending ? (
                              <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 font-bold text-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
                                <ShieldAlert className="h-3 w-3" /> Pending Review
                              </span>
                            ) : isActive ? (
                              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 font-bold text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300">
                                <CheckCircle className="h-3 w-3" /> Active
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-1 rounded-full bg-rose-100 px-2 py-0.5 font-bold text-rose-800 dark:bg-rose-950/60 dark:text-rose-300">
                                <XCircle className="h-3 w-3" /> Disabled
                              </span>
                            )}
                          </td>
                          <td className="px-4 py-3.5 text-[11px] text-slate-500 dark:text-slate-400">
                            <div>Registered: {new Date(u.created_at).toLocaleDateString()}</div>
                            {u.last_login_at && (
                              <div className="text-slate-400">
                                Last login: {new Date(u.last_login_at).toLocaleDateString()}
                              </div>
                            )}
                          </td>
                          <td className="px-5 py-3.5 text-right">
                            <div className="flex items-center justify-end gap-1.5">
                              {isPending ? (
                                <button
                                  type="button"
                                  onClick={() => handleStatusChange(u.id, 'active')}
                                  className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-2.5 py-1 text-xs font-bold text-white shadow-sm hover:bg-emerald-500"
                                  title="Authorize and activate officer account"
                                >
                                  <UserCheck className="h-3.5 w-3.5" />
                                  Approve
                                </button>
                              ) : isActive ? (
                                <button
                                  type="button"
                                  onClick={() => handleStatusChange(u.id, 'disabled')}
                                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2 py-1 text-xs font-semibold text-rose-600 hover:bg-rose-50 dark:border-slate-700 dark:hover:bg-rose-950/30"
                                  title="Deactivate account"
                                >
                                  <UserMinus className="h-3 w-3" />
                                  Deactivate
                                </button>
                              ) : (
                                <button
                                  type="button"
                                  onClick={() => handleStatusChange(u.id, 'active')}
                                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2 py-1 text-xs font-semibold text-emerald-600 hover:bg-emerald-50 dark:border-slate-700 dark:hover:bg-emerald-950/30"
                                  title="Re-activate account"
                                >
                                  <UserCheck className="h-3 w-3" />
                                  Activate
                                </button>
                              )}
                            </div>
                          </td>
                        </tr>
                      )
                    })
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* --- SCAN ACTIVITY TAB --- */}
      {activeTab === 'scans' && (
        <div className="space-y-4">
          <ScanHistoryView
            onOpenScan={onOpenScan}
            title="System-Wide Compliance Scan Activity"
            subtitle="Audited repository of commodity package label screening runs"
          />
        </div>
      )}

      {/* --- SETTINGS TAB --- */}
      {activeTab === 'settings' && (
        <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900 space-y-6">
          <h2 className="text-base font-bold text-slate-900 dark:text-white">System Infrastructure & Ruleset</h2>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
              <span className="text-xs font-bold text-slate-500 uppercase">MongoDB Database</span>
              <p className="mt-1 text-sm font-semibold text-slate-900 dark:text-white">Connected & Indexed</p>
              <p className="text-xs text-slate-400 mt-0.5">Database: legal_metrology_db</p>
            </div>
            <div className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
              <span className="text-xs font-bold text-slate-500 uppercase">OCR Engine</span>
              <p className="mt-1 text-sm font-semibold text-slate-900 dark:text-white">
                {health?.ocr_ready ? 'PaddleOCR Online' : 'PaddleOCR Initializing'}
              </p>
              <p className="text-xs text-slate-400 mt-0.5">Barcode: {health?.barcode_backend || 'pyzbar'}</p>
            </div>
            <div className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
              <span className="text-xs font-bold text-slate-500 uppercase">Rules Specification</span>
              <p className="mt-1 text-sm font-semibold text-slate-900 dark:text-white">
                {health?.rules_count || 49} in-force rules
              </p>
              <p className="text-xs text-slate-400 mt-0.5">Version: {health?.rules_version || '2026.09.30-1'}</p>
            </div>
            <div className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
              <span className="text-xs font-bold text-slate-500 uppercase">Security Configuration</span>
              <p className="mt-1 text-sm font-semibold text-slate-900 dark:text-white">Role-Based Access Control</p>
              <p className="text-xs text-slate-400 mt-0.5">JWT HS256 / Bcrypt password hashing</p>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
