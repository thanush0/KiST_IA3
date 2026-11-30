import { Shield, User, Wallet } from "lucide-react";
import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { UnlockWallet } from "../components/Layout";
import { Alert, Button, Card, PageHeader, useToast } from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { useAuth } from "../lib/auth";

export function SettingsPage() {
  const { user, secret, changePassword } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();

  const [next, setNext] = useState("");
  const [error, setError] = useState<string | null>(null);

  const [pwCurrent, setPwCurrent] = useState("");
  const [pwNext, setPwNext] = useState("");
  const [pwConfirm, setPwConfirm] = useState("");
  const [pwError, setPwError] = useState<string | null>(null);
  const [pwBusy, setPwBusy] = useState(false);

  if (!user) return null;
  if (!secret) {
    return (
      <>
        <PageHeader title="Settings" />
        <UnlockWallet />
      </>
    );
  }

  const saveName = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await api.patch("/auth/profile", { name: next });
      toast("Name updated");
      setNext("");
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const savePassword = async (e: FormEvent) => {
    e.preventDefault();
    setPwError(null);
    if (pwNext !== pwConfirm) {
      setPwError("New password and confirmation do not match.");
      return;
    }
    setPwBusy(true);
    try {
      await changePassword(pwCurrent, pwNext);
      toast("Password changed");
      setPwCurrent("");
      setPwNext("");
      setPwConfirm("");
      navigate("/app");
    } catch (err) {
      setPwError(errorMessage(err));
    } finally {
      setPwBusy(false);
    }
  };

  return (
    <>
      <PageHeader title="Settings" description="Manage your account." />

      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-6">
          <div className="flex items-center gap-2">
            <User className="h-5 w-5 text-slate-400" aria-hidden />
            <h2 className="font-semibold text-slate-900">Account</h2>
          </div>
          <dl className="mt-4 space-y-2 text-sm">
            <div className="flex justify-between">
              <dt className="text-slate-500">Email</dt>
              <dd className="font-medium text-slate-900">{user.email}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-500">Name</dt>
              <dd className="font-medium text-slate-900">{user.name}</dd>
            </div>
            {user.role === "student" && (
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">College</dt>
                <dd className="text-right font-medium text-slate-900">
                  {user.college?.name ?? "Not linked"}
                </dd>
              </div>
            )}
            <div className="flex justify-between">
              <dt className="text-slate-500">Wallet</dt>
              <dd className="inline-flex items-center gap-1.5 font-medium text-slate-900">
                <Wallet className="h-3.5 w-3.5" aria-hidden />
                Unlocked
              </dd>
            </div>
          </dl>

          <form onSubmit={saveName} className="mt-5 space-y-3">
            {error && <Alert>{error}</Alert>}
            <label htmlFor="new-name" className="block text-sm font-medium text-slate-700">
              Change display name
            </label>
            <div className="flex gap-2">
              <input
                id="new-name"
                value={next}
                onChange={(e) => setNext(e.target.value)}
                maxLength={100}
                placeholder={user.name}
                className="block w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm"
              />
              <Button type="submit" disabled={!next.trim()}>
                Save
              </Button>
            </div>
          </form>
        </Card>

        <Card className="p-6">
          <div className="flex items-center gap-2">
            <Shield className="h-5 w-5 text-slate-400" aria-hidden />
            <h2 className="font-semibold text-slate-900">Change password</h2>
          </div>
          <p className="mt-1 text-sm text-slate-500">
            Your wallet key will be re-encrypted with the new password.
          </p>
          <form onSubmit={savePassword} className="mt-5 space-y-3">
            {pwError && <Alert>{pwError}</Alert>}
            <label htmlFor="pw-current" className="block text-sm font-medium text-slate-700">
              Current password
            </label>
            <input
              id="pw-current"
              type="password"
              value={pwCurrent}
              onChange={(e) => setPwCurrent(e.target.value)}
              required
              autoComplete="current-password"
              className="block w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm"
            />
            <label htmlFor="pw-next" className="block text-sm font-medium text-slate-700">
              New password
            </label>
            <input
              id="pw-next"
              type="password"
              value={pwNext}
              onChange={(e) => setPwNext(e.target.value)}
              required
              minLength={10}
              autoComplete="new-password"
              className="block w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm"
            />
            <p className="text-xs text-slate-500">At least 10 characters.</p>
            <label htmlFor="pw-confirm" className="block text-sm font-medium text-slate-700">
              Confirm new password
            </label>
            <input
              id="pw-confirm"
              type="password"
              value={pwConfirm}
              onChange={(e) => setPwConfirm(e.target.value)}
              required
              minLength={10}
              autoComplete="new-password"
              className="block w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm"
            />
            <Button type="submit" loading={pwBusy} className="w-full">
              Change password
            </Button>
          </form>
        </Card>
      </div>

      <Card className="mt-6 p-6">
        <h2 className="font-semibold text-slate-900">Privacy</h2>
        <ul className="mt-3 list-inside list-disc space-y-1.5 text-sm text-slate-600">
          <li>
            Your wallet key is encrypted in the browser with a key derived from your password
            (PBKDF2-SHA256, 310,000 iterations, AES-256-GCM). The server never sees it in plaintext.
          </li>
          <li>
            Credential attributes are stored on the server so they can be shown to you, but they are
            never sent to verifiers - only the proof is.
          </li>
          <li>
            Issuer signing keys are encrypted at rest (HKDF-SHA256 + AES-256-GCM) and never exposed.
          </li>
          <li>
            The server uses the same zero-knowledge worker as the browser for proof verification, so
            any proof that verifies is cryptographically valid.
          </li>
        </ul>
      </Card>

      <div className="mt-6 flex justify-end">
        <Link to="/receipt" className="text-sm font-medium text-brand-700 hover:text-brand-800">
          Check a receipt
        </Link>
      </div>
    </>
  );
}