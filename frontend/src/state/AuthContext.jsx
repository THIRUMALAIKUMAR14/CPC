import { createContext, useContext, useEffect, useState, useCallback } from 'react'
import * as api from '../api.js'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [token, setToken] = useState(() => localStorage.getItem('cpc_auth_token'))
  const [loading, setLoading] = useState(true)

  // On mount, verify existing session token
  useEffect(() => {
    let cancelled = false
    const checkSession = async () => {
      const savedToken = localStorage.getItem('cpc_auth_token')
      if (!savedToken) {
        setUser(null)
        setLoading(false)
        return
      }

      try {
        const profile = await api.getMe()
        if (!cancelled) {
          setUser(profile)
        }
      } catch (err) {
        console.warn('Session expired or invalid:', err)
        if (!cancelled) {
          localStorage.removeItem('cpc_auth_token')
          setToken(null)
          setUser(null)
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    checkSession()
    return () => {
      cancelled = true
    }
  }, [])

  const loginUser = useCallback(async (email, password, rememberMe = false) => {
    const res = await api.login({ email, password, remember_me: rememberMe })
    if (res.token) {
      localStorage.setItem('cpc_auth_token', res.token)
      setToken(res.token)
    }
    setUser(res.user)
    return res
  }, [])

  const signupUser = useCallback(async (formData) => {
    const res = await api.signup(formData)
    // If account is active right away, save token
    if (res.token) {
      localStorage.setItem('cpc_auth_token', res.token)
      setToken(res.token)
      setUser(res.user)
    }
    return res
  }, [])

  const logoutUser = useCallback(async () => {
    try {
      await api.logout()
    } catch {
      // ignore network errors on logout
    } finally {
      localStorage.removeItem('cpc_auth_token')
      setToken(null)
      setUser(null)
    }
  }, [])

  const refreshUser = useCallback(async () => {
    try {
      const profile = await api.getMe()
      setUser(profile)
      return profile
    } catch {
      return null
    }
  }, [])

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        loading,
        isAuthenticated: !!user,
        loginUser,
        signupUser,
        logoutUser,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within an AuthProvider')
  return ctx
}
