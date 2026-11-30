import {
  BadgeCheck,
  Building2,
  LayoutDashboard,
  LogOut,
  Menu,
  ScanLine,
  Settings,
  ShieldCheck,
  Store,
  Wallet,
  X,
} from "lucide-react";
import { useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { Link, NavLink, Navigate, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api, errorMessage } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { MerchantProfile, Role } from "../lib/types";
import { statusMessage } from "../pages/MerchantPage";
import { Alert, Button, Card, Input, Logo, PageLoader, cx, useLoad, useToast } from "./ui";

interface NavItem {
  to: string;
  label: string;
  icon: typeof Wallet;
  end?: boolean;
  /** Roles that may see this item; omitted means everyone. */
  roles?: Role[];
}

const NAV: NavItem[] = [
  { to: "/app", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/app/wallet", label: "Wallet", icon: Wallet, roles: ["student"] },
  { to: "/app/issuer", label: "Issue", icon: Building2, roles: ["college"] },
  { to: "/app/merchant", label: "Business", icon: Store, roles: ["merchant"] },
  { to: "/app/verifier", label: "Rules", icon: ScanLine, roles: ["merchant"] },
  { to: "/app/checks", label: "Checks", icon: BadgeCheck, roles: ["merchant"] },
  { to: "/app/admin", label: "Administration", icon: ShieldCheck, roles: ["admin"] },
  { to: "/app/settings", label: "Settings", icon: Settings },
];

/** Renders its children only for the given roles; everyone else goes back to the overview. */
export function RequireRole({ roles, children }: { roles: Role[]; children: ReactNode }) {
  const { user } = useAuth();
  if (user && !roles.includes(user.role)) return <Navigate to="/app" replace />;
  return <>{children}</>;
}

/** Sends signed-out visitors to the login page and brings them back afterwards. */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <PageLoader />;
  if (!user) {
    const next = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?next=${next}`} replace />;
  }
  return <>{children}</>;
}

/** Students must verify their email before they can claim credentials. */
function VerifyEmailBanner() {
  const { user } = useAuth();
  const [state, setState] = useState<"idle" | "busy" | "sent">("idle");
  const [error, setError] = useState<string | null>(null);
  if (!user || user.role !== "student" || user.email_verified) return null;

  const resend = async () => {
    setState("busy");
    setError(null);
    try {
      await api.post("/auth/resend-verification", { email: user.email });
      setState("sent");
    } catch (err) {
      setError(errorMessage(err));
      setState("idle");
    }
  };

  return (
    <div className="mb-6">
      <Alert tone="info">
        <p>
          <strong>Verify your email address</strong> to claim credentials. We sent a link to{" "}
          {user.email}.
        </p>
        {error && <p className="mt-1 text-red-700">{error}</p>}
        <div className="mt-2">
          {state === "sent" ? (
            <span>A new link is on its way.</span>
          ) : (
            <button
              type="button"
              onClick={resend}
              disabled={state === "busy"}
              className="font-medium underline underline-offset-2 disabled:opacity-60"
            >
              Resend verification email
            </button>
          )}
        </div>
      </Alert>
    </div>
  );
}

/** Merchants who are not approved yet are told so on every page. */
function MerchantStatusBanner() {
  const { user } = useAuth();
  const { pathname } = useLocation();
  const me = useLoad(
    () =>
      user?.role === "merchant"
        ? api.get<{ merchant: MerchantProfile }>("/merchants/me")
        : Promise.resolve(null),
    [user?.id, pathname],
  );
  const status = me.data?.merchant.status;
  const text = status ? statusMessage(status) : null;
  if (!text || pathname === "/app/merchant") return null;
  return (
    <div className="mb-6">
      <Alert tone="info">
        {text}{" "}
        <Link to="/app/merchant" className="font-medium underline underline-offset-2">
          View status
        </Link>
      </Alert>
    </div>
  );
}

export function AppLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const [open, setOpen] = useState(false);

  const signOut = async () => {
    await logout().catch(() => undefined);
    toast("Signed out");
    navigate("/");
  };

  const links = (
    <nav className="flex flex-col gap-1" aria-label="Main">
      {NAV.filter((item) => !item.roles || (user && item.roles.includes(user.role))).map(
        ({ to, label, icon: Icon, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          onClick={() => setOpen(false)}
          className={({ isActive }) =>
            cx(
              "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
              isActive
                ? "bg-brand-50 text-brand-800"
                : "text-slate-600 hover:bg-slate-100 hover:text-slate-900",
            )
          }
        >
          <Icon className="h-4.5 w-4.5" aria-hidden />
          {label}
        </NavLink>
        ),
      )}
    </nav>
  );

  const account = (
    <div className="border-t border-slate-200 pt-4">
      <div className="px-3">
        <p className="truncate text-sm font-medium text-slate-900">{user?.name}</p>
        <p className="truncate text-xs text-slate-500">{user?.email}</p>
      </div>
      <button
        type="button"
        onClick={signOut}
        className="mt-3 flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100"
      >
        <LogOut className="h-4.5 w-4.5" aria-hidden />
        Sign out
      </button>
    </div>
  );

  return (
    <div className="min-h-screen lg:flex">
      <aside className="hidden w-64 shrink-0 flex-col justify-between border-r border-slate-200 bg-white p-4 lg:sticky lg:top-0 lg:flex lg:h-screen">
        <div>
          <Link to="/app" className="mb-6 block px-2 pt-1">
            <Logo />
          </Link>
          {links}
        </div>
        {account}
      </aside>

      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-slate-200 bg-white px-4 py-3 lg:hidden">
        <Link to="/app">
          <Logo />
        </Link>
        <button
          type="button"
          aria-label={open ? "Close menu" : "Open menu"}
          aria-expanded={open}
          onClick={() => setOpen((v) => !v)}
          className="rounded-lg p-2 text-slate-600 hover:bg-slate-100"
        >
          {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </header>
      {open && (
        <div className="fixed inset-x-0 top-[57px] z-20 animate-rise border-b border-slate-200 bg-white p-4 shadow-lg lg:hidden">
          {links}
          <div className="mt-4">{account}</div>
        </div>
      )}

      <main className="min-w-0 flex-1">
        <div className="mx-auto max-w-5xl px-4 py-6 sm:px-6 lg:px-8 lg:py-10">
          <VerifyEmailBanner />
          <MerchantStatusBanner />
          <Outlet />
        </div>
      </main>
    </div>
  );
}

/** Minimal chrome for public pages (sign in, verify, receipt). */
export function PublicLayout({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-3 sm:px-6">
          <Link to="/">
            <Logo />
          </Link>
          {user ? (
            <Link to="/app" className="text-sm font-medium text-brand-700 hover:text-brand-800">
              Open dashboard
            </Link>
          ) : (
            <Link to="/login" className="text-sm font-medium text-brand-700 hover:text-brand-800">
              Sign in
            </Link>
          )}
        </div>
      </header>
      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-8 sm:px-6 sm:py-12">{children}</main>
      <footer className="border-t border-slate-200 py-5 text-center text-xs text-slate-500">
        <BadgeCheck className="mr-1 inline h-3.5 w-3.5" aria-hidden />
        Proofs are generated on your device. Your credential data is never sent to verifiers.
      </footer>
    </div>
  );
}

/** Shown when a session exists but the wallet secret is not on this device yet. */
export function UnlockWallet() {
  const { unlock } = useAuth();
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await unlock(password);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card className="mx-auto max-w-md p-6">
      <div className="mb-4 grid h-11 w-11 place-items-center rounded-full bg-brand-50 text-brand-700">
        <Wallet className="h-5 w-5" aria-hidden />
      </div>
      <h2 className="text-lg font-semibold text-slate-900">Unlock your wallet</h2>
      <p className="mt-1 text-sm text-slate-500">
        Your wallet key is stored encrypted. Enter your account password to unlock it on this
        device.
      </p>
      <form onSubmit={submit} className="mt-5 space-y-4">
        {error && <Alert>{error}</Alert>}
        <Input
          label="Password"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <Button type="submit" loading={busy} className="w-full">
          Unlock wallet
        </Button>
      </form>
    </Card>
  );
}
