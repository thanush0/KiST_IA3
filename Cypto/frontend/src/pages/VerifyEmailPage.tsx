import { CheckCircle2, XCircle } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { PublicLayout } from "../components/Layout";
import { Card, PageLoader } from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { useAuth } from "../lib/auth";
import { extractToken, readStashedToken } from "../lib/claim";

type State = { kind: "working" } | { kind: "ok" } | { kind: "failed"; message: string };

/** Opened from the verification email: /verify-email#t=<token>. */
export function VerifyEmailPage() {
  const { user, refresh } = useAuth();
  const [state, setState] = useState<State>({ kind: "working" });
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return; // React strict mode runs effects twice; the token is single-use
    started.current = true;
    const token = extractToken(window.location.hash);
    // Remove the token from the address bar straight away.
    window.history.replaceState(null, "", window.location.pathname);
    if (!token) {
      setState({ kind: "failed", message: "This verification link is not valid." });
      return;
    }
    api
      .post("/auth/verify-email", { token })
      .then(async () => {
        setState({ kind: "ok" });
        if (user) await refresh().catch(() => undefined);
      })
      .catch((err) => setState({ kind: "failed", message: errorMessage(err) }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const hasPendingClaim = readStashedToken() !== null;
  return (
    <PublicLayout>
      {state.kind === "working" ? (
        <PageLoader label="Verifying your email" />
      ) : (
        <Card className="mx-auto max-w-md p-6 text-center sm:p-8">
          {state.kind === "ok" ? (
            <>
              <CheckCircle2 className="mx-auto h-10 w-10 text-emerald-600" aria-hidden />
              <h1 className="mt-3 text-xl font-semibold text-slate-900">Email verified</h1>
              <p className="mt-2 text-sm text-slate-600">
                Thank you. Your college email address is confirmed. For security, return to the sign-in
                page and log in manually to access your student account.
              </p>
              <Link
                to={hasPendingClaim ? "/login?next=%2Fclaim" : "/login"}
                className="mt-5 inline-block font-medium text-brand-700 hover:text-brand-800"
              >
                {hasPendingClaim ? "Continue claiming your credential" : "Sign in"}
              </Link>
            </>
          ) : (
            <>
              <XCircle className="mx-auto h-10 w-10 text-red-600" aria-hidden />
              <h1 className="mt-3 text-xl font-semibold text-slate-900">Could not verify</h1>
              <p className="mt-2 text-sm text-slate-600">{state.message}</p>
              <p className="mt-2 text-sm text-slate-500">
                Return to sign-in and request a new verification link using your college email address.
              </p>
              <Link
                to={hasPendingClaim ? "/login?next=%2Fclaim" : "/login"}
                className="mt-5 inline-block font-medium text-brand-700 hover:text-brand-800"
              >
                Sign in
              </Link>
            </>
          )}
        </Card>
      )}
    </PublicLayout>
  );
}
