import React, { createContext, useContext, useEffect, useState } from 'react';
import { authService } from '../services/authService';
import { supabase } from '../services/supabase';

const AuthContext = createContext(null);

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const { data: { subscription } } = supabase.auth.onAuthStateChange((event, session) => {
      if (event !== 'TOKEN_REFRESHED') {
        const account = session?.user;
        setUser(account ? {
          id: account.id,
          email: account.email,
          name: account.user_metadata?.display_name || account.user_metadata?.full_name || account.email,
        } : null);
      }
      setLoading(false);
    });
    return () => subscription.unsubscribe();
  }, []);

  const updateUser = (updatedUser) => {
    setUser(previous => previous && { ...previous, ...updatedUser });
  };

  return (
    <AuthContext.Provider value={{ user, loading, updateUser, ...authService }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used within an AuthProvider');
  return context;
};
