import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { toast } from "sonner";

import { api, ApiError, getStoredCsrf, readStoredOrgId, storeCsrf, storeOrgId } from "@/lib/api";

export interface SessionUser {
  user_id: string;
  display_name: string;
  is_active: boolean;
}

export interface Branch {
  id: string;
  organization_id: string;
  code: string;
  name: string;
  status: string;
}

type AuthStatus = "loading" | "anonymous" | "authenticated";

interface AuthContextValue {
  status: AuthStatus;
  user: SessionUser | null;
  orgId: string | null;
  login: (identity: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  setOrgId: (orgId: string) => void;
  clearOrgId: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<SessionUser | null>(null);
  const [orgId, setOrgIdState] = useState<string | null>(() => {
    const stored = readStoredOrgId();
    api.setOrgId(stored);
    return stored;
  });

  // Clean a one-time ?org_id= from the address bar after adopting it.
  useEffect(() => {
    const url = new URL(window.location.href);
    if (url.searchParams.has("org_id")) {
      url.searchParams.delete("org_id");
      window.history.replaceState({}, "", `${url.pathname}${url.search}${url.hash}`);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    const csrf = getStoredCsrf();
    if (!csrf) {
      setStatus("anonymous");
      return;
    }
    api
      .get<SessionUser>("/auth/session", { org: false, auth: false })
      .then((session) => {
        if (cancelled) return;
        setUser(session);
        setStatus("authenticated");
      })
      .catch(() => {
        if (cancelled) return;
        storeCsrf(null);
        setUser(null);
        setStatus("anonymous");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    const onUnauthorized = () => {
      setStatus((prev) => {
        if (prev === "authenticated") {
          toast.error("Session ended", {
            description: "Your session expired or was revoked. Sign in again to continue.",
          });
        }
        return "anonymous";
      });
      storeCsrf(null);
      setUser(null);
      queryClient.clear();
    };
    window.addEventListener("pyrb:unauthorized", onUnauthorized);
    return () => window.removeEventListener("pyrb:unauthorized", onUnauthorized);
  }, [queryClient]);

  const login = useCallback(
    async (identity: string, password: string) => {
      const result = await api.post<{ csrf_token: string; user_id: string; display_name: string }>(
        "/auth/login",
        {
          org: false,
          auth: false,
          idempotencyKey: null,
          body: { login_identity: identity, password },
        },
      );
      storeCsrf(result.csrf_token);
      setUser({ user_id: result.user_id, display_name: result.display_name, is_active: true });
      setStatus("authenticated");
      queryClient.clear();
    },
    [queryClient],
  );

  const logout = useCallback(async () => {
    try {
      await api.post<void>("/auth/logout", { org: false, idempotencyKey: null });
    } catch {
      /* even when the session was already expired, clear client state */
    }
    storeCsrf(null);
    setUser(null);
    setStatus("anonymous");
    queryClient.clear();
  }, [queryClient]);

  const setOrgId = useCallback(
    (next: string) => {
      const normalized = next.trim().toLowerCase();
      storeOrgId(normalized);
      setOrgIdState(normalized);
      void queryClient.invalidateQueries();
    },
    [queryClient],
  );

  const clearOrgId = useCallback(() => {
    storeOrgId(null);
    setOrgIdState(null);
    queryClient.clear();
  }, [queryClient]);

  const value = useMemo<AuthContextValue>(
    () => ({ status, user, orgId, login, logout, setOrgId, clearOrgId }),
    [status, user, orgId, login, logout, setOrgId, clearOrgId],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

/* -------------------------------------------------------------------------- */
/*  Permissions                                                                */
/* -------------------------------------------------------------------------- */

interface PermissionsValue {
  permissions: string[] | null;
  loading: boolean;
  /** Optimistic while the effective-permission list is unavailable (403). */
  can: (code?: string | string[] | null) => boolean;
  known: boolean;
}

const PermissionsContext = createContext<PermissionsValue>({
  permissions: null,
  loading: false,
  can: () => true,
  known: false,
});

export function PermissionsProvider({ children }: { children: ReactNode }) {
  const { user, orgId, status } = useAuth();
  const query = useQuery({
    queryKey: ["effective-permissions", orgId, user?.user_id],
    queryFn: () =>
      api.get<{ user_id: string; org_id: string; permissions: string[] }>(
        `/iam/users/${user!.user_id}/permissions`,
      ),
    enabled: status === "authenticated" && !!user && !!orgId,
    retry: false,
    staleTime: 60_000,
  });

  const value = useMemo<PermissionsValue>(() => {
    const known = query.isSuccess && Array.isArray(query.data?.permissions);
    const set = new Set(known ? query.data!.permissions : []);
    return {
      permissions: known ? query.data!.permissions : null,
      loading: query.isLoading,
      known,
      can: (code) => {
        if (!code) return true;
        if (!known) return true;
        const codes = Array.isArray(code) ? code : [code];
        // Platform capabilities are global and deliberately excluded from the
        // org-scoped effective-permissions response. Keep UI gating optimistic
        // for platform codes and let the API enforce them.
        if (codes.some((item) => item.startsWith("iam:platform."))) return true;
        return codes.some((item) => set.has(item));
      },
    };
  }, [query.isSuccess, query.data, query.isLoading]);

  return <PermissionsContext.Provider value={value}>{children}</PermissionsContext.Provider>;
}

export function usePermissions(): PermissionsValue {
  return useContext(PermissionsContext);
}

/* -------------------------------------------------------------------------- */
/*  Branch scope                                                               */
/* -------------------------------------------------------------------------- */

const BRANCH_KEY = "pyrb.branch_id";

interface BranchValue {
  branches: Branch[];
  loading: boolean;
  error: unknown;
  branchId: string | null;
  branch: Branch | null;
  setBranchId: (id: string | null) => void;
}

const BranchContext = createContext<BranchValue>({
  branches: [],
  loading: false,
  error: null,
  branchId: null,
  branch: null,
  setBranchId: () => undefined,
});

export function BranchProvider({ children }: { children: ReactNode }) {
  const { orgId, status } = useAuth();
  const [branchId, setBranchIdState] = useState<string | null>(() => {
    try {
      return localStorage.getItem(BRANCH_KEY);
    } catch {
      return null;
    }
  });

  const query = useQuery({
    queryKey: ["branches", orgId],
    queryFn: () => api.get<Branch[]>("/org/branches"),
    enabled: status === "authenticated" && !!orgId,
    retry: false,
    staleTime: 60_000,
  });

  const branches = query.data ?? [];
  const branch = useMemo(
    () => branches.find((item) => item.id === branchId) ?? null,
    [branches, branchId],
  );

  useEffect(() => {
    if (branchId && query.isSuccess && !branches.some((item) => item.id === branchId)) {
      setBranchIdState(null);
      try {
        localStorage.removeItem(BRANCH_KEY);
      } catch {
        /* ignore */
      }
    }
  }, [branchId, branches, query.isSuccess]);

  const setBranchId = useCallback((id: string | null) => {
    setBranchIdState(id);
    try {
      if (id) localStorage.setItem(BRANCH_KEY, id);
      else localStorage.removeItem(BRANCH_KEY);
    } catch {
      /* ignore */
    }
  }, []);

  const value = useMemo<BranchValue>(
    () => ({
      branches,
      loading: query.isLoading,
      error: query.error,
      branchId,
      branch,
      setBranchId,
    }),
    [branches, query.isLoading, query.error, branchId, branch, setBranchId],
  );

  return <BranchContext.Provider value={value}>{children}</BranchContext.Provider>;
}

export function useBranch(): BranchValue {
  return useContext(BranchContext);
}

/* -------------------------------------------------------------------------- */
/*  Theme                                                                      */
/* -------------------------------------------------------------------------- */

type Theme = "light" | "dark";

interface ThemeValue {
  theme: Theme;
  toggle: () => void;
}

const ThemeContext = createContext<ThemeValue>({ theme: "light", toggle: () => undefined });

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(() => {
    try {
      return localStorage.getItem("pyrb.theme") === "dark" ? "dark" : "light";
    } catch {
      return "light";
    }
  });

  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
    try {
      localStorage.setItem("pyrb.theme", theme);
    } catch {
      /* ignore */
    }
  }, [theme]);

  const value = useMemo<ThemeValue>(
    () => ({ theme, toggle: () => setTheme((prev) => (prev === "dark" ? "light" : "dark")) }),
    [theme],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeValue {
  return useContext(ThemeContext);
}

export function isApiStatus(error: unknown, status: number): boolean {
  return error instanceof ApiError && error.status === status;
}
