"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api/client";
import {
  clearAuthSession,
  getAccessToken,
  getRefreshToken,
  getTenantId,
  setAccessToken,
  setRefreshToken,
  setTenantId,
  type AuthTenant,
  type AuthTenantApiRow,
  type AuthUser,
} from "@/lib/auth/session";

type AuthContextValue = {
  ready: boolean;
  user: AuthUser | null;
  tenants: AuthTenant[];
  tenantId: string | null;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  selectTenant: (tenantId: string) => void;
  refreshProfile: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

async function loadProfile(): Promise<{
  user: AuthUser;
  tenants: AuthTenant[];
}> {
  const [user, tenantsBody] = await Promise.all([
    api.get<AuthUser>("/v1/auth/me"),
    api.get<{ items: AuthTenantApiRow[] }>("/v1/auth/tenants"),
  ]);
  const tenants: AuthTenant[] = (tenantsBody.items ?? []).map((row) => ({
    id: row.tenant_id,
    name: row.name,
    status: row.status,
    role: row.role,
  }));
  return { user, tenants };
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [ready, setReady] = useState(false);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [tenants, setTenants] = useState<AuthTenant[]>([]);
  const [tenantId, setTenantIdState] = useState<string | null>(null);

  const logout = useCallback(() => {
    const refresh = getRefreshToken();
    if (refresh) {
      void api.post("/v1/auth/logout", { refresh_token: refresh }).catch(() => {});
    }
    clearAuthSession();
    setUser(null);
    setTenants([]);
    setTenantIdState(null);
    // Avoid usePathname() here — it blocks root-layout prerender under Cache Components.
    router.replace("/login");
  }, [router]);

  const refreshProfile = useCallback(async () => {
    const token = getAccessToken();
    if (!token) {
      setUser(null);
      setTenants([]);
      setTenantIdState(null);
      return;
    }
    try {
      const { user: me, tenants: list } = await loadProfile();
      setUser(me);
      setTenants(list);
      const stored = getTenantId();
      const next =
        (stored && list.some((t) => t.id === stored) && stored) ||
        list[0]?.id ||
        null;
      if (next) {
        setTenantId(next);
        setTenantIdState(next);
      } else {
        setTenantIdState(null);
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        clearAuthSession();
        setUser(null);
        setTenants([]);
        setTenantIdState(null);
        throw err;
      }
      throw err;
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        if (getAccessToken()) {
          await refreshProfile();
        }
      } catch {
        // stay logged out
      } finally {
        if (!cancelled) setReady(true);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [refreshProfile]);

  const login = useCallback(
    async (email: string, password: string) => {
      const body = await api.post<{
        access_token: string;
        refresh_token?: string;
      }>("/v1/auth/login", {
        email,
        password,
      });
      setAccessToken(body.access_token);
      if (body.refresh_token) setRefreshToken(body.refresh_token);
      const { user: me, tenants: list } = await loadProfile();
      setUser(me);
      setTenants(list);
      const next = list[0]?.id ?? null;
      if (next) {
        setTenantId(next);
        setTenantIdState(next);
      }
    },
    [],
  );

  const selectTenant = useCallback((id: string) => {
    setTenantId(id);
    setTenantIdState(id);
  }, []);

  const value = useMemo(
    () => ({
      ready,
      user,
      tenants,
      tenantId,
      login,
      logout,
      selectTenant,
      refreshProfile,
    }),
    [
      ready,
      user,
      tenants,
      tenantId,
      login,
      logout,
      selectTenant,
      refreshProfile,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return ctx;
}
