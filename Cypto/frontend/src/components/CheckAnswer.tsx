import { AlertCircle, CheckCircle2, Loader2, ShieldCheck, XCircle } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AttributeList } from "../pages/WalletPage";
import { api, ApiError, errorMessage } from "../lib/api";
import { useAuth } from "../lib/auth";
import { formatCountdown, secondsLeft, studentReasonText } from "../lib/checks";
import { formatExpiry } from "../lib/format";
import { generateProof, unmetProblem } from "../lib/prover";
import type {
  Challenge,
  CheckAnswer as Answer,
  DeclineReason,
  PublicCheck,
  WalletCredential,
} from "../lib/types";
import { UnlockWallet } from "./Layout";
import { Alert, Badge, Button, Card, EmptyState, PageLoader, StatusBadge, useLoad } from "./ui";

interface TreeResponse {
  depth: number;
  root: string;
  leaves: string[];
}

interface CheckState {
  check: PublicCheck;
  challenge: Challenge | null;
}

/** The student's side of one verification check: shows what is asked, waits for explicit
 *  approval, builds the proof in the browser and reports the server's verdict. */
export function CheckAnswer({
  checkId,
  next,
  onSettled,
}: {
  checkId: string;
  /** Where sign-in should return to. */
  next: string;
  /** Called once with the verdict the server reported. */
  onSettled?: (eligible: boolean) => void;
}) {
  const { user, secret } = useAuth();
  const state = useLoad(() => api.get<CheckState>(`/checks/${checkId}`), [checkId]);
  const wallet = useLoad(
    () =>
      user?.role === "student"
        ? api.get<{ credentials: WalletCredential[] }>("/wallet/credentials")
        : Promise.resolve({ credentials: [] as WalletCredential[] }),
    [user?.id],
  );
  const [proving, setProving] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const settle = useCallback(
    (verdict: Answer) => {
      setAnswer(verdict);
      if (!verdict.retry) onSettled?.(verdict.result === "ELIGIBLE");
    },
    [onSettled],
  );

  const prove = async (credential: WalletCredential) => {
    if (!secret) return;
    setProving(credential.id);
    setProblem(null);
    setNotice(null);
    try {
      // The nonce, time and bounds come from the server: nothing here is chosen by the page.
      const fresh = await api.get<CheckState>(`/checks/${checkId}`);
      if (!fresh.challenge) {
        state.setData(fresh);
        return;
      }
      const unmet = unmetProblem(credential, fresh.challenge);
      if (unmet) throw new Error(unmet.message);
      const tree = await api.get<TreeResponse>(`/issuers/${fresh.challenge.issuer.id}/tree`);
      const { proof, publicSignals } = await generateProof(
        credential,
        secret,
        fresh.challenge,
        tree.leaves,
      );
      const response = await api.post<Answer>(`/checks/${checkId}/proofs`, {
        challenge: fresh.challenge.challenge,
        proof,
        public_signals: publicSignals,
      });
      if (response.retry) {
        setNotice(
          "The issuer's registry changed while the proof was being made. Please approve again.",
        );
        state.setData({ check: response.check, challenge: fresh.challenge });
      } else {
        settle(response);
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) void state.reload(true);
      setProblem(errorMessage(err));
    } finally {
      setProving(null);
    }
  };

  const decline = async (reason: DeclineReason) => {
    setProblem(null);
    try {
      const response = await api.post<{ check: PublicCheck }>(`/checks/${checkId}/decline`, {
        reason,
      });
      settle({
        result: "NOT_ELIGIBLE",
        reason: response.check.reason,
        retry: false,
        check: response.check,
      });
    } catch (err) {
      setProblem(errorMessage(err));
    }
  };

  if (state.loading) return <PageLoader label="Loading request" />;
  if (state.error || !state.data) {
    return (
      <Card className="p-6 text-center">
        <AlertCircle className="mx-auto h-10 w-10 text-red-500" aria-hidden />
        <h2 className="mt-3 font-semibold text-slate-900">Could not load this request</h2>
        <p className="mt-1 text-sm text-slate-500">{state.error ?? "Request not found."}</p>
        <Link to="/" className="mt-5 block text-sm font-medium text-brand-700 hover:text-brand-800">
          Back to home
        </Link>
      </Card>
    );
  }

  const { check, challenge } = state.data;
  const rule = check.rule;
  const settled = answer?.check ?? (check.eligibility ? check : null);

  if (settled) {
    return <Result check={settled} receipt={answer?.receipt_code} />;
  }
  if (!rule || !challenge) {
    return (
      <Alert tone="info">
        This verification request is no longer open. Ask the merchant for a new one.
      </Alert>
    );
  }

  const matching = (wallet.data?.credentials ?? []).filter((c) => c.schema.id === rule.schema.id);
  const here = encodeURIComponent(next);

  return (
    <div className="space-y-5">
      <div>
        <p className="text-sm text-slate-500">
          <span className="font-medium text-slate-800">{check.merchant.name}</span> is asking you to
          prove something
        </p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-900">{rule.name}</h1>
        {rule.description && <p className="mt-2 text-sm text-slate-600">{rule.description}</p>}
      </div>

      <Card className="p-5">
        <h2 className="font-semibold text-slate-900">What you will prove</h2>
        <p className="mt-1 text-sm text-slate-500">
          A {rule.schema.name} credential from {rule.issuer}
          {rule.conditions.length > 0 ? " where:" : " that is valid and not revoked."}
        </p>
        {rule.conditions.length > 0 && (
          <ul className="mt-3 space-y-1.5" role="list">
            {rule.conditions.map((c) => (
              <li key={c} className="flex items-center gap-2 text-sm text-slate-700">
                <CheckCircle2 className="h-4 w-4 shrink-0 text-brand-600" aria-hidden />
                {c}
              </li>
            ))}
          </ul>
        )}
        <div className="mt-4 space-y-1.5 rounded-lg bg-slate-50 p-3 text-xs text-slate-600">
          <p>
            <strong>{check.merchant.name}</strong> will learn only <strong>Eligible</strong> or{" "}
            <strong>Not eligible</strong>. Your name, date of birth and credential values are never
            sent.
          </p>
          <p>
            The proof is built on your device and works only for this request.{" "}
            <Countdown expiresAt={check.expires_at} />
          </p>
          {rule.single_use && <p>This offer accepts each credential only once.</p>}
        </div>
      </Card>

      {!user && (
        <Card className="p-6 text-center">
          <h3 className="font-semibold text-slate-900">Sign in to use your wallet</h3>
          <p className="mt-1 text-sm text-slate-500">Your credentials live in your ProofPass wallet.</p>
          <div className="mt-5 flex justify-center gap-3">
            <Link
              to={`/login?next=${here}`}
              className="rounded-lg bg-brand-700 px-4 py-2 text-sm font-medium text-white hover:bg-brand-800"
            >
              Sign in
            </Link>
            <Link
              to={`/register?next=${here}`}
              className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Create account
            </Link>
          </div>
        </Card>
      )}

      {user && user.role !== "student" && (
        <Alert tone="info">
          You are signed in as a {user.role}. Only a student account holds credentials; sign out
          and use your student account.
        </Alert>
      )}

      {user?.role === "student" && !secret && <UnlockWallet />}

      {user?.role === "student" && secret && (
        <>
          {wallet.loading && <PageLoader label="Checking your wallet" />}
          {notice && <Alert tone="info">{notice}</Alert>}
          {problem && <Alert>{problem}</Alert>}
          {!wallet.loading && matching.length === 0 && (
            <EmptyState
              icon={<ShieldCheck className="h-6 w-6" />}
              title="You have no matching credential"
              action={
                <div className="flex flex-wrap justify-center gap-3">
                  <Link
                    to="/app/wallet"
                    className="text-sm font-medium text-brand-700 hover:text-brand-800"
                  >
                    Open your wallet
                  </Link>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => void decline("no_matching_credential")}
                  >
                    Tell the merchant I am not eligible
                  </Button>
                </div>
              }
            >
              This request needs a {rule.schema.name} credential from {rule.issuer}.
            </EmptyState>
          )}
          {!wallet.loading && matching.length > 0 && (
            <ul className="space-y-4" role="list">
              {matching.map((cred) => {
                const unmet = unmetProblem(cred, challenge);
                return (
                  <li key={cred.id}>
                    <Card className="p-5">
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <p className="truncate font-semibold text-slate-900">{cred.schema.name}</p>
                          <p className="truncate text-sm text-slate-500">{cred.issuer.name}</p>
                        </div>
                        <StatusBadge status={cred.status} />
                      </div>
                      <div className="mt-4">
                        <AttributeList fields={cred.schema.fields} attributes={cred.attributes} />
                        <p className="mt-3 text-xs text-slate-500">{formatExpiry(cred.expires_at)}</p>
                      </div>
                      {unmet ? (
                        <div className="mt-4 space-y-3">
                          <p>
                            <Badge tone="amber">Not eligible</Badge>{" "}
                            <span className="text-sm text-slate-600">{unmet.message}</span>
                          </p>
                          <Button
                            variant="secondary"
                            size="sm"
                            onClick={() => void decline(unmet.code)}
                          >
                            Tell the merchant I am not eligible
                          </Button>
                        </div>
                      ) : (
                        <Button
                          className="mt-4 w-full"
                          onClick={() => void prove(cred)}
                          disabled={proving !== null}
                        >
                          {proving === cred.id ? (
                            <>
                              <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
                              Generating proof…
                            </>
                          ) : (
                            `Approve and prove to ${check.merchant.name}`
                          )}
                        </Button>
                      )}
                    </Card>
                  </li>
                );
              })}
            </ul>
          )}
          {!wallet.loading && matching.length > 0 && (
            <div className="text-center">
              <button
                type="button"
                onClick={() => void decline("declined")}
                disabled={proving !== null}
                className="text-sm text-slate-500 underline underline-offset-2 hover:text-slate-700"
              >
                Decline to share a proof
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}

function Countdown({ expiresAt }: { expiresAt: string }) {
  const [left, setLeft] = useState(() => secondsLeft(expiresAt));
  useEffect(() => {
    const timer = window.setInterval(() => setLeft(secondsLeft(expiresAt)), 1000);
    return () => window.clearInterval(timer);
  }, [expiresAt]);
  return left > 0 ? <>This request expires in {formatCountdown(left)}.</> : <>This request has expired.</>;
}

function Result({ check, receipt }: { check: PublicCheck; receipt?: string }) {
  const eligible = check.eligibility === "ELIGIBLE";
  return (
    <Card className="p-8 text-center">
      <div
        className={`mx-auto grid h-16 w-16 place-items-center rounded-full ${
          eligible ? "bg-emerald-50 text-emerald-600" : "bg-amber-50 text-amber-600"
        }`}
      >
        {eligible ? (
          <CheckCircle2 className="h-8 w-8" aria-hidden />
        ) : (
          <XCircle className="h-8 w-8" aria-hidden />
        )}
      </div>
      <h2 className="mt-4 text-xl font-semibold text-slate-900">
        {eligible ? "You are eligible" : "Not eligible"}
      </h2>
      <p className="mt-1 text-sm text-slate-500">
        {eligible
          ? `${check.merchant.name} now knows you meet the conditions. Nothing else was shared.`
          : studentReasonText(check.reason)}
      </p>
      {receipt && (
        <>
          <p className="mt-5 text-xs uppercase tracking-wider text-slate-500">Receipt code</p>
          <p className="mt-1 font-mono text-lg font-semibold text-slate-900">{receipt}</p>
          <Link
            to={`/receipt/${receipt}`}
            className="mt-5 inline-flex items-center gap-2 rounded-lg bg-brand-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-brand-800"
          >
            View receipt <ShieldCheck className="h-4 w-4" aria-hidden />
          </Link>
        </>
      )}
    </Card>
  );
}
