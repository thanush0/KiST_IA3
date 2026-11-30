import { Building2, CheckCircle2, MailCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { PublicLayout, UnlockWallet } from "../components/Layout";
import { Alert, Button, Card, PageLoader, useLoad, useToast } from "../components/ui";
import { api, ApiError, errorMessage } from "../lib/api";
import { useAuth } from "../lib/auth";
import { captureToken, clearStashedToken } from "../lib/claim";
import { formatDate, formatExpiry } from "../lib/format";
import type { LookupResult, OfferPreview } from "../lib/types";
import { AttributeList } from "./WalletPage";

const NEXT = encodeURIComponent("/claim");

function Message({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <Card className="mx-auto max-w-lg p-6 sm:p-8">
      <h1 className="text-xl font-semibold text-slate-900">{title}</h1>
      <div className="mt-2 space-y-3 text-sm text-slate-600">{children}</div>
    </Card>
  );
}

const DEAD_STATES = {
  invalid: {
    title: "This claim link is not valid",
    body: "Check that you opened the whole link from the email. If it still fails, ask your college to send a new invitation.",
  },
  claimed: {
    title: "This credential has already been claimed",
    body: "Each invitation works once. If you claimed it, you will find it in your wallet.",
  },
  cancelled: {
    title: "This invitation was cancelled",
    body: "The college withdrew this invitation. Contact them if you think this is a mistake.",
  },
  expired: {
    title: "This invitation has expired",
    body: "Ask your college to send you a new invitation.",
  },
} as const;

/** Opened from the emailed link: /claim#t=<token>. */
export function ClaimPage() {
  // Read the token (and remove it from the address bar) exactly once.
  const [token] = useState(() => captureToken(window.location, window.history));
  const { user, loading: authLoading } = useAuth();

  if (authLoading) return <PageLoader />;
  return (
    <PublicLayout>
      {token ? <ClaimFlow token={token} signedIn={user !== null} /> : <Dead state="invalid" />}
    </PublicLayout>
  );
}

function Dead({ state }: { state: keyof typeof DEAD_STATES }) {
  const { user } = useAuth();
  return (
    <Message title={DEAD_STATES[state].title}>
      <p>{DEAD_STATES[state].body}</p>
      <Link
        to={user ? "/app" : "/login"}
        className="inline-block font-medium text-brand-700 hover:text-brand-800"
      >
        {user ? "Go to your dashboard" : "Sign in"}
      </Link>
    </Message>
  );
}

function ClaimFlow({ token, signedIn }: { token: string; signedIn: boolean }) {
  const lookup = useLoad(() => api.post<LookupResult>("/invitations/lookup", { token }), [token]);

  if (lookup.loading) return <PageLoader label="Checking your invitation" />;
  if (lookup.error || !lookup.data) {
    return <Alert>{lookup.error ?? "Could not check this invitation. Please try again."}</Alert>;
  }
  const info = lookup.data;
  if (info.state !== "pending") return <Dead state={info.state} />;

  return (
    <div className="mx-auto max-w-lg space-y-5">
      <Card className="p-6 sm:p-8">
        <div className="mb-4 grid h-11 w-11 place-items-center rounded-full bg-brand-50 text-brand-700">
          <Building2 className="h-5 w-5" aria-hidden />
        </div>
        <h1 className="text-xl font-semibold text-slate-900">
          {info.college} has issued you a credential
        </h1>
        <p className="mt-2 text-sm text-slate-600">
          This invitation was sent to <strong>{info.invited_email_hint}</strong> and is valid until{" "}
          {formatDate(info.expires_at)}. You need an account with that exact email address, verified,
          to claim it.
        </p>
      </Card>
      {signedIn ? (
        <SignedIn token={token} />
      ) : (
        <Card className="p-6">
          <h2 className="font-semibold text-slate-900">Sign in to continue</h2>
          <p className="mt-1 text-sm text-slate-500">
            New here? Create an account with the email address this invitation was sent to.
          </p>
          <div className="mt-4 flex flex-wrap gap-3">
            <Link to={`/register?next=${NEXT}`}>
              <Button>Create an account</Button>
            </Link>
            <Link to={`/login?next=${NEXT}`}>
              <Button variant="secondary">Sign in</Button>
            </Link>
          </div>
        </Card>
      )}
    </div>
  );
}

function SignedIn({ token }: { token: string }) {
  const { user, secret, refresh } = useAuth();
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  if (!user) return null;
  if (user.role !== "student") {
    return (
      <Alert>
        Credentials can only be claimed by a student account. You are signed in as a {user.role}.
        Sign out and use the account for the invited email address.
      </Alert>
    );
  }

  if (!user.email_verified) {
    const resend = async () => {
      setBusy(true);
      setProblem(null);
      try {
        await api.post("/auth/resend-verification", { email: user.email });
        setSent(true);
      } catch (err) {
        setProblem(errorMessage(err));
      } finally {
        setBusy(false);
      }
    };
    const check = async () => {
      setBusy(true);
      try {
        await refresh();
      } catch (err) {
        setProblem(errorMessage(err));
      } finally {
        setBusy(false);
      }
    };
    return (
      <Card className="p-6">
        <div className="mb-3 grid h-10 w-10 place-items-center rounded-full bg-amber-50 text-amber-700">
          <MailCheck className="h-5 w-5" aria-hidden />
        </div>
        <h2 className="font-semibold text-slate-900">Verify your email address first</h2>
        <p className="mt-1 text-sm text-slate-600">
          We sent a verification link to <strong>{user.email}</strong>. Open it, then come back here.
          Verification proves the invitation reached the right person.
        </p>
        {problem && (
          <div className="mt-3">
            <Alert>{problem}</Alert>
          </div>
        )}
        {sent && (
          <div className="mt-3">
            <Alert tone="success">A new verification email is on its way.</Alert>
          </div>
        )}
        <div className="mt-4 flex flex-wrap gap-3">
          <Button onClick={check} loading={busy}>
            I have verified
          </Button>
          <Button variant="secondary" onClick={resend} disabled={busy}>
            Resend email
          </Button>
        </div>
        <p className="mt-3 text-xs text-slate-500">
          Signed in as {user.email}. Wrong account? Sign out from the dashboard.
        </p>
      </Card>
    );
  }

  if (!secret) {
    return (
      <>
        <Alert tone="info">Unlock your wallet so the credential can be bound to your key.</Alert>
        <UnlockWallet />
      </>
    );
  }
  return <Preview token={token} />;
}

function Preview({ token }: { token: string }) {
  const navigate = useNavigate();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [claimError, setClaimError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const preview = useLoad(() => api.post<OfferPreview>("/wallet/offers/preview", { token }), [token]);

  useEffect(() => {
    if (!done) return;
    const timer = window.setTimeout(() => navigate("/app/wallet", { replace: true }), 1800);
    return () => window.clearTimeout(timer);
  }, [done, navigate]);

  if (done) {
    return (
      <Card className="p-6 text-center">
        <CheckCircle2 className="mx-auto h-10 w-10 text-emerald-600" aria-hidden />
        <h2 className="mt-3 text-lg font-semibold text-slate-900">Added to your wallet</h2>
        <p className="mt-1 text-sm text-slate-500">Taking you to your wallet…</p>
      </Card>
    );
  }
  if (preview.loading) return <PageLoader label="Loading the credential" />;
  if (preview.error || !preview.data) {
    return (
      <Alert>
        {preview.error ?? "Could not load this credential."}{" "}
        {preview.error?.includes("not issued to your account") &&
          "Sign in with the email address the invitation was sent to."}
      </Alert>
    );
  }
  const data = preview.data;

  const accept = async () => {
    setBusy(true);
    setClaimError(null);
    try {
      await api.post("/wallet/offers/claim", { token });
      clearStashedToken();
      toast("Credential added to your wallet");
      setDone(true);
    } catch (err) {
      setClaimError(errorMessage(err));
      setBusy(false);
      // Single-use / cancelled / expired: nothing left to try with this token.
      if (err instanceof ApiError && (err.status === 409 || err.status === 410)) {
        clearStashedToken();
      }
    }
  };

  return (
    <Card className="p-6">
      <h2 className="font-semibold text-slate-900">{data.schema.name}</h2>
      <p className="mt-0.5 text-sm text-slate-500">Issued by {data.issuer.name}</p>
      <div className="mt-4">
        <AttributeList fields={data.schema.fields} attributes={data.attributes} />
      </div>
      <p className="mt-4 text-xs text-slate-500">{formatExpiry(data.expires_at)}</p>
      <p className="mt-4 rounded-lg bg-slate-50 p-3 text-sm text-slate-600">
        Claiming binds this credential to your wallet key. Only you will be able to prove things
        with it, and this invitation stops working.
      </p>
      {claimError && (
        <div className="mt-4">
          <Alert>{claimError}</Alert>
        </div>
      )}
      <div className="mt-5 flex justify-end">
        <Button onClick={accept} loading={busy}>
          Claim credential
        </Button>
      </div>
    </Card>
  );
}
