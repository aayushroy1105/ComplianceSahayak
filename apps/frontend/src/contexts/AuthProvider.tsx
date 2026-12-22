import React, { useState, useEffect, useRef } from 'react';
import type { SessionLogin, UserResponse } from '../api/types';
import { getSessionBinding, setSessionBinding } from '../api/client';
import { authApi } from '../api/auth';
import { AuthContext } from './AuthContext';

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [sessionMessage, setSessionMessage] = useState('');
  const channel = useRef<BroadcastChannel | null>(null);

  useEffect(() => {
    let enabled = true;
    const invalidate = () => {
      setUser(null);
      setSessionMessage('Your session changed or expired. Sign in to continue.');
    };
    const verify = async () => {
      const binding = getSessionBinding();
      if (!binding) return;
      try {
        const me = await authApi.getMe();
        if (enabled && binding === getSessionBinding()) setUser(me);
      } catch {
        if (enabled && binding === getSessionBinding()) invalidate();
      }
    };
    window.addEventListener('officer-session-invalid', invalidate);
    window.addEventListener('focus', verify);
    window.addEventListener('pageshow', verify);
    if (typeof BroadcastChannel !== 'undefined') {
      channel.current = new BroadcastChannel('officer-session-change');
      channel.current.onmessage = verify;
    }
    void verify().finally(() => { if (enabled) setIsLoading(false); });
    return () => {
      enabled = false;
      window.removeEventListener('officer-session-invalid', invalidate);
      window.removeEventListener('focus', verify);
      window.removeEventListener('pageshow', verify);
      channel.current?.close();
      channel.current = null;
    };
  }, []);

  const login = async (session: SessionLogin) => {
    setUser(null);
    setSessionBinding(session.session_id);
    channel.current?.postMessage('changed');
    try {
      const me = await authApi.getMe();
      if (getSessionBinding() !== session.session_id || me.id !== session.user.id) {
        throw new Error('Your session changed. Sign in to continue.');
      }
      setUser(me);
      setSessionMessage('');
    } catch (error) {
      if (getSessionBinding() === session.session_id) setSessionBinding(null);
      throw error;
    }
  };

  const logout = async () => {
    const binding = getSessionBinding();
    if (!binding) return;
    try {
      await authApi.logout();
      setSessionMessage('');
    } catch {
      setSessionMessage('Sign out could not be confirmed. Close this browser session or sign in and try again.');
    } finally {
      if (getSessionBinding() === binding) {
        setSessionBinding(null);
        setUser(null);
      }
      channel.current?.postMessage('changed');
    }
  };

  return (
    <AuthContext.Provider value={{ user, isAuthenticated: !!user, isLoading, sessionMessage, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
};
