import type { User } from '@/shared/api';
import { ApiError, setUnauthorizedHandler } from '@/shared/api';
import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query';
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { authApi } from './api';

interface AuthContextValue {
  user: User | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  isAdmin: boolean;
  isCaptain: boolean;
  captainSports: string[];
  isAuthModalOpen: boolean;
  openAuthModal: () => void;
  closeAuthModal: () => void;
  login: (username: string, password: string) => Promise<User>;
  logout: () => Promise<void>;
  logoutAll: () => Promise<void>;
}

const SESSION_KEY = ['session', 'me'] as const;
const AuthContext = createContext<AuthContextValue | null>(null);

function setSession(cache: QueryClient, user: User | null): void {
  cache.removeQueries({ predicate: (query) => query.queryKey[0] !== SESSION_KEY[0] });
  cache.setQueryData(SESSION_KEY, user);
}

interface AuthProviderProps {
  children: ReactNode;
}

export function AuthProvider({ children }: AuthProviderProps): React.JSX.Element {
  const cache = useQueryClient();
  const [isAuthModalOpen, setIsAuthModalOpen] = useState(false);
  const closeAuthModal = useCallback(() => setIsAuthModalOpen(false), []);
  const session = useQuery({
    queryKey: SESSION_KEY,
    queryFn: ({ signal }) =>
      authApi.me(signal).catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 401) return null;
        throw error;
      }),
  });

  useEffect(() => {
    localStorage.removeItem('auth_token');
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      if (cache.getQueryData(SESSION_KEY) === null) return;
      setSession(cache, null);
    });
    return () => setUnauthorizedHandler(null);
  }, [cache]);

  const signIn = useMutation({ mutationFn: authApi.login });
  const signOut = useMutation({ mutationFn: authApi.logout, onSettled: () => setSession(cache, null) });
  const signOutAll = useMutation({ mutationFn: authApi.logoutAll, onSettled: () => setSession(cache, null) });
  const login = async (username: string, password: string): Promise<User> => {
    const result = await signIn.mutateAsync({ username, password });
    setSession(cache, result);
    closeAuthModal();
    return result;
  };
  const user = session.data ?? null;

  const value: AuthContextValue = {
    user,
    isLoading: session.isLoading,
    isAuthenticated: user !== null,
    isAdmin: user?.role === 'admin',
    isCaptain: user?.role === 'captain',
    captainSports: user?.captain_sports ?? [],
    isAuthModalOpen,
    openAuthModal: () => setIsAuthModalOpen(true),
    closeAuthModal,
    login,
    logout: async () => {
      await signOut.mutateAsync();
    },
    logoutAll: async () => {
      await signOutAll.mutateAsync();
    },
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return ctx;
}
