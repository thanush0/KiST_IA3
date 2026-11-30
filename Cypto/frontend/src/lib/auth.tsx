import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { api, setCsrfToken, setUnauthorizedHandler } from "./api";
import type { User, Vault } from "./types";
import {
  cacheSecret,
  clearCachedSecrets,
  commitmentOf,
  decryptSecret,
  encryptSecret,
  generateSecret,
  loadCachedSecret,
} from "./vault";

interface SessionResponse {
  user: User;
  csrf_token: string;
}

export interface MerchantRegistrationForm {
  business_name: string;
  description: string;
  website: string;
  category: string;
  owner_name: string;
  email: string;
  business_email?: string;
  password: string;
}

interface AuthState {
  user: User | null;
  loading: boolean;
  /** Decrypted holder secret; null while the wallet is locked. */
  secret: string | null;
  login(email: string, password: string): Promise<void>;
  register(
    name: string,
    email: string,
    password: string,
  ): Promise<{ registered: boolean; verification_sent: boolean }>;
  /** Creates a merchant account plus its (unapproved) business profile. */
  registerMerchant(form: MerchantRegistrationForm): Promise<void>;
  logout(): Promise<void>;
  /** Re-reads the signed-in user (e.g. after verifying their email). */
  refresh(): Promise<void>;
  unlock(password: string): Promise<void>;
  updateName(name: string): Promise<void>;
  changePassword(current: string, next: string): Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

/** Restores the wallet secret from the server vault, creating one on first use. */
async function openWallet(user: User, password: string): Promise<string> {
  const identity = await api.get<{ commitment: string | null; vault: Vault | null }>(
    "/wallet/identity",
  );
  let secret: string;
  if (identity.vault) {
    secret = await decryptSecret(identity.vault, password);
    if (commitmentOf(secret) !== identity.commitment) {
      throw new Error("Wallet vault does not match this account");
    }
  } else {
    secret = generateSecret();
    await api.put("/wallet/identity", {
      commitment: commitmentOf(secret),
      vault: await encryptSecret(secret, password),
    });
  }
  cacheSecret(user.id, secret);
  return secret;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [secret, setSecret] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const reset = useCallback(() => {
    setCsrfToken(null);
    clearCachedSecrets();
    setUser(null);
    setSecret(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(reset);
    api
      .get<SessionResponse>("/auth/me")
      .then((session) => {
        setCsrfToken(session.csrf_token);
        setUser(session.user);
        setSecret(loadCachedSecret(session.user.id));
      })
      .catch(() => reset())
      .finally(() => setLoading(false));
    return () => setUnauthorizedHandler(null);
  }, [reset]);

  const startSession = useCallback(async (session: SessionResponse, password: string) => {
    setCsrfToken(session.csrf_token);
    const opened = await openWallet(session.user, password);
    setSecret(opened);
    setUser({ ...session.user, has_identity: true });
  }, []);

  const value = useMemo<AuthState>(
    () => ({
      user,
      loading,
      secret,
      async login(email, password) {
        await startSession(
          await api.post<SessionResponse>("/auth/login", { email, password }),
          password,
        );
      },
      async register(name, email, password) {
        return api.post<{ registered: boolean; verification_sent: boolean }>("/auth/register", {
          name,
          email,
          password,
        });
      },
      async registerMerchant(form) {
        await startSession(
          await api.post<SessionResponse>("/merchants/register", form),
          form.password,
        );
      },
      async logout() {
        try {
          await api.post("/auth/logout");
        } finally {
          reset();
        }
      },
      async refresh() {
        const session = await api.get<SessionResponse>("/auth/me");
        setCsrfToken(session.csrf_token);
        setUser(session.user);
      },
      async unlock(password) {
        if (!user) throw new Error("Not signed in");
        setSecret(await openWallet(user, password));
      },
      async updateName(name) {
        const res = await api.patch<{ user: User }>("/auth/profile", { name });
        setUser(res.user);
      },
      async changePassword(current, next) {
        if (!secret) throw new Error("Unlock your wallet first");
        await api.post("/auth/change-password", {
          current_password: current,
          new_password: next,
          vault: await encryptSecret(secret, next),
        });
      },
    }),
    [user, loading, secret, startSession, reset],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
