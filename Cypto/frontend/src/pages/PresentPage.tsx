import { AlertCircle, CheckCircle2, Loader2, ShieldCheck } from "lucide-react";
import { useCallback, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { PublicLayout, UnlockWallet } from "../components/Layout";
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  PageLoader,
  StatusBadge,
  useLoad,
} from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { useAuth } from "../lib/auth";
import { formatExpiry } from "../lib/format";
import { generateProof, unmetReason } from "../lib/prover";
import type { Challenge, VerificationRequest, WalletCredential } from "../lib/types";
import { AttributeList } from "./WalletPage";

interface TreeResponse {
  depth: number;
  root: string;
  leaves: string[];
}

interface ProofResult {
  receiptCode: string;
}

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <PublicLayout>
      <div className="mx-auto max-w-2xl space-y-5">{children}</div>
    </PublicLayout>
  );
}

export function PresentPage() {
  const { id } = useParams<{ id: string }>();
  const { user, secret } = useAuth();

  const request = useLoad(() => api.get<{ request: VerificationRequest }>(`/requests/${id}`), [id]);
  const wallet = useLoad(
    () =>
      user
        ? api.get<{ credentials: WalletCredential[] }>("/wallet/credentials")
        : Promise.resolve({ credentials: [] as WalletCredential[] }),
    [user?.id],
  );
  // A preview challenge is only used to tell which credentials qualify; a fresh
  // one is requested for the actual proof so it cannot expire while the user reads.
  const preview = useLoad(
    () => api.post<Challenge>(`/requests/${id}/challenge`),
    [id],
  );

  const [proving, setProving] = useState<string | null>(null);
  const [proveError, setProveError] = useState<string | null>(null);
  const [result, setResult] = useState<ProofResult | null>(null);

  const present = useCallback(
    async (credential: WalletCredential) => {
      if (!secret || !request.data) return;
      setProving(credential.id);
      setProveError(null);
      try {
        const challenge = await api.post<Challenge>(`/requests/${id}/challenge`);
        const reason = unmetReason(credential, challenge);
        if (reason) throw new Error(reason);
        const tree = await api.get<TreeResponse>(`/issuers/${challenge.issuer.id}/tree`);
        const { proof, publicSignals } = await generateProof(
          credential,
          secret,
          challenge,
          tree.leaves,
        );
        const response = await api.post<{ verified: boolean; receipt_code: string }>(
          `/requests/${id}/proofs`,
          { challenge: challenge.challenge, proof, public_signals: publicSignals },
        );
        setResult({ receiptCode: response.receipt_code });
      } catch (err) {
        setProveError(errorMessage(err));
      } finally {
        setProving(null);
      }
    },
    [id, secret, request.data],
  );

  if (request.loading) {
    return (
      <PublicLayout>
        <PageLoader label="Loading request" />
      </PublicLayout>
    );
  }
  if (request.error || !request.data) {
    return (
      <Shell>
        <Card className="p-6 text-center">
          <AlertCircle className="mx-auto h-10 w-10 text-red-500" aria-hidden />
          <h2 className="mt-3 font-semibold text-slate-900">Could not load this request</h2>
          <p className="mt-1 text-sm text-slate-500">{request.error ?? "Request not found."}</p>
          <Link to="/" className="mt-5 block text-sm font-medium text-brand-700 hover:text-brand-800">
            Back to home
          </Link>
        </Card>
      </Shell>
    );
  }

  const req = request.data.request;

  if (result) {
    return (
      <Shell>
        <Card className="p-8 text-center">
          <div className="mx-auto grid h-16 w-16 place-items-center rounded-full bg-emerald-50 text-emerald-600">
            <CheckCircle2 className="h-8 w-8" aria-hidden />
          </div>
          <h2 className="mt-4 text-xl font-semibold text-slate-900">Proof verified</h2>
          <p className="mt-1 text-sm text-slate-500">
            {req.verifier} now knows your credential meets the request. Nothing else was shared.
          </p>
          <p className="mt-5 text-xs uppercase tracking-wider text-slate-500">Receipt code</p>
          <p className="mt-1 font-mono text-lg font-semibold text-slate-900">
            {result.receiptCode}
          </p>
          <Link
            to={`/receipt/${result.receiptCode}`}
            className="mt-6 inline-flex items-center gap-2 rounded-lg bg-brand-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-brand-800"
          >
            View receipt <ShieldCheck className="h-4 w-4" aria-hidden />
          </Link>
        </Card>
      </Shell>
    );
  }

  const matching = (wallet.data?.credentials ?? []).filter((c) => c.schema.id === req.schema.id);

  return (
    <Shell>
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{req.name}</h1>
        <p className="mt-1 text-sm text-slate-500">
          Requested by <span className="font-medium text-slate-700">{req.verifier}</span>
        </p>
        {req.description && <p className="mt-2 text-sm text-slate-600">{req.description}</p>}
      </div>

      <Card className="p-5">
        <h2 className="font-semibold text-slate-900">What you will prove</h2>
        <p className="mt-1 text-sm text-slate-500">
          A {req.schema.name} credential from {req.schema.issuer.name}
          {req.conditions.length > 0 ? " where:" : " that is valid and not revoked."}
        </p>
        {req.conditions.length > 0 && (
          <ul className="mt-3 space-y-1.5" role="list">
            {req.conditions.map((c) => (
              <li key={c} className="flex items-center gap-2 text-sm text-slate-700">
                <CheckCircle2 className="h-4 w-4 shrink-0 text-brand-600" aria-hidden />
                {c}
              </li>
            ))}
          </ul>
        )}
        <p className="mt-4 rounded-lg bg-slate-50 p-3 text-xs text-slate-600">
          The proof is built on your device. {req.verifier} receives only the proof, never the
          credential values.
        </p>
      </Card>

      {!req.active && <Alert tone="info">This request is closed and no longer accepts proofs.</Alert>}

      {req.active && !user && (
        <Card className="p-6 text-center">
          <h3 className="font-semibold text-slate-900">Sign in to use your wallet</h3>
          <p className="mt-1 text-sm text-slate-500">
            Your credentials live in your ProofPass wallet.
          </p>
          <div className="mt-5 flex justify-center gap-3">
            <Link
              to={`/login?next=${encodeURIComponent(`/verify/${req.id}`)}`}
              className="rounded-lg bg-brand-700 px-4 py-2 text-sm font-medium text-white hover:bg-brand-800"
            >
              Sign in
            </Link>
            <Link
              to={`/register?next=${encodeURIComponent(`/verify/${req.id}`)}`}
              className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Create account
            </Link>
          </div>
        </Card>
      )}

      {req.active && user && !secret && <UnlockWallet />}

      {req.active && user && secret && (
        <>
          {(wallet.loading || preview.loading) && <PageLoader label="Checking your wallet" />}
          {proveError && <Alert>{proveError}</Alert>}
          {!wallet.loading && !preview.loading && matching.length === 0 && (
            <EmptyState
              icon={<ShieldCheck className="h-6 w-6" />}
              title="You have no matching credential"
              action={
                <Link
                  to="/app/wallet"
                  className="text-sm font-medium text-brand-700 hover:text-brand-800"
                >
                  Open your wallet
                </Link>
              }
            >
              This request needs a {req.schema.name} credential from {req.schema.issuer.name}.
            </EmptyState>
          )}
          {!wallet.loading && !preview.loading && matching.length > 0 && (
            <ul className="space-y-4" role="list">
              {matching.map((cred) => {
                const reason = preview.data ? unmetReason(cred, preview.data) : null;
                return (
                  <li key={cred.id}>
                    <Card className="p-5">
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <p className="truncate font-semibold text-slate-900">
                            {cred.schema.name}
                          </p>
                          <p className="truncate text-sm text-slate-500">{cred.issuer.name}</p>
                        </div>
                        <StatusBadge status={cred.status} />
                      </div>
                      <div className="mt-4">
                        <AttributeList fields={cred.schema.fields} attributes={cred.attributes} />
                        <p className="mt-3 text-xs text-slate-500">{formatExpiry(cred.expires_at)}</p>
                      </div>
                      {reason ? (
                        <p className="mt-4">
                          <Badge tone="amber">Not eligible</Badge>{" "}
                          <span className="text-sm text-slate-600">{reason}</span>
                        </p>
                      ) : (
                        <Button
                          className="mt-4 w-full"
                          onClick={() => void present(cred)}
                          disabled={proving !== null}
                        >
                          {proving === cred.id ? (
                            <>
                              <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
                              Generating proof…
                            </>
                          ) : (
                            "Prove with this credential"
                          )}
                        </Button>
                      )}
                    </Card>
                  </li>
                );
              })}
            </ul>
          )}
        </>
      )}
    </Shell>
  );
}
