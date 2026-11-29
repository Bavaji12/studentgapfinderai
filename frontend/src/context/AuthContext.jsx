import React, { createContext, useContext, useEffect, useState } from 'react';
import api from '../api/client';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try {
      const saved = localStorage.getItem('gapfinder_user');
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [token, setToken] = useState(() => localStorage.getItem('gapfinder_token'));
  const [loading, setLoading] = useState(Boolean(localStorage.getItem('gapfinder_token')));

  useEffect(() => {
    let active = true;
    async function verifySession() {
      if (!token) {
        setLoading(false);
        return;
      }
      try {
        const res = await api.get('/api/auth/me');
        if (active) {
          setUser(res.data);
          localStorage.setItem('gapfinder_user', JSON.stringify(res.data));
        }
      } catch {
        if (active) {
          localStorage.removeItem('gapfinder_token');
          localStorage.removeItem('gapfinder_user');
          setToken(null);
          setUser(null);
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    verifySession();
    return () => {
      active = false;
    };
  }, [token]);

  const login = async (email, password) => {
    const res = await api.post('/api/auth/login', { email, password });
    const { access_token, user: loggedUser } = res.data;
    localStorage.setItem('gapfinder_token', access_token);
    localStorage.setItem('gapfinder_user', JSON.stringify(loggedUser));
    setToken(access_token);
    setUser(loggedUser);
    return loggedUser;
  };

  const register = async (name, email, password) => {
    const res = await api.post('/api/auth/register', { name, email, password });
    const { access_token, user: newUser } = res.data;
    localStorage.setItem('gapfinder_token', access_token);
    localStorage.setItem('gapfinder_user', JSON.stringify(newUser));
    setToken(access_token);
    setUser(newUser);
    return newUser;
  };

  const logout = () => {
    localStorage.removeItem('gapfinder_token');
    localStorage.removeItem('gapfinder_user');
    setToken(null);
    setUser(null);
  };

  const refreshUser = async () => {
    const res = await api.get('/api/auth/me');
    setUser(res.data);
    localStorage.setItem('gapfinder_user', JSON.stringify(res.data));
    return res.data;
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        loading,
        isAuthenticated: Boolean(token && user),
        login,
        register,
        logout,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
