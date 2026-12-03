import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { fetchAuthMe, loginUser, signupUser } from "../api/authApi";
import {
  AUTH_TOKEN_STORAGE_KEY,
  AUTH_USER_STORAGE_KEY,
  registerUnauthorizedHandler,
} from "../api/client";
import {
  AuthTokenResponse,
  LoginPayload,
  SignupPayload,
  UserProfile,
} from "../types/auth";

export interface AuthContextValue {
  user: UserProfile | null;
  token: string | null;
  loading: boolean;
  isAuthenticated: boolean;
  isBranchLocked: boolean;
  lockedBranchId: string | null;
  login: (payload: LoginPayload) => Promise<UserProfile>;
  signup: (payload: SignupPayload) => Promise<UserProfile>;
  logout: () => void;
  refreshMe: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

function readStoredToken(): string | null {
  try {
    return window.localStorage.getItem(AUTH_TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

function readStoredUser(): UserProfile | null {
  try {
    const raw = window.localStorage.getItem(AUTH_USER_STORAGE_KEY);
    if (!raw) return null;
    return JSON.parse(raw) as UserProfile;
  } catch {
    return null;
  }
}

function persistSession(token: string, user: UserProfile): void {
  try {
    window.localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, token);
    window.localStorage.setItem(AUTH_USER_STORAGE_KEY, JSON.stringify(user));
  } catch {
    // Ignore storage errors in restricted browser modes
  }
}

function clearPersistedSession(): void {
  try {
    window.localStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
    window.localStorage.removeItem(AUTH_USER_STORAGE_KEY);
  } catch {
    // Ignore storage errors
  }
}

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const [token, setToken] = useState<string | null>(readStoredToken);
  const [user, setUser] = useState<UserProfile | null>(readStoredUser);
  const [loading, setLoading] = useState<boolean>(() => Boolean(readStoredToken()));

  const logout = useCallback(() => {
    clearPersistedSession();
    setToken(null);
    setUser(null);
  }, []);

  useEffect(() => {
    registerUnauthorizedHandler(logout);
    return () => registerUnauthorizedHandler(null);
  }, [logout]);

  const applyAuthResponse = useCallback((res: AuthTokenResponse): UserProfile => {
    persistSession(res.access_token, res.user);
    setToken(res.access_token);
    setUser(res.user);
    return res.user;
  }, []);

  const refreshMe = useCallback(async () => {
    const currentToken = readStoredToken();
    if (!currentToken) {
      setLoading(false);
      return;
    }
    try {
      const me = await fetchAuthMe();
      persistSession(currentToken, me.user);
      setToken(currentToken);
      setUser(me.user);
    } catch {
      logout();
    } finally {
      setLoading(false);
    }
  }, [logout]);

  useEffect(() => {
    if (token) {
      void refreshMe();
    } else {
      setLoading(false);
    }
    // Run session verification on mount
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const login = useCallback(
    async (payload: LoginPayload): Promise<UserProfile> => {
      const res = await loginUser(payload);
      return applyAuthResponse(res);
    },
    [applyAuthResponse]
  );

  const signup = useCallback(
    async (payload: SignupPayload): Promise<UserProfile> => {
      const res = await signupUser(payload);
      return applyAuthResponse(res);
    },
    [applyAuthResponse]
  );

  const isBranchLocked =
    user?.role === "branch_manager" && Boolean(user.assigned_branch_id);
  const lockedBranchId = isBranchLocked ? user?.assigned_branch_id ?? null : null;

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      token,
      loading,
      isAuthenticated: Boolean(token && user),
      isBranchLocked,
      lockedBranchId,
      login,
      signup,
      logout,
      refreshMe,
    }),
    [
      user,
      token,
      loading,
      isBranchLocked,
      lockedBranchId,
      login,
      signup,
      logout,
      refreshMe,
    ]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider.");
  }
  return ctx;
}
