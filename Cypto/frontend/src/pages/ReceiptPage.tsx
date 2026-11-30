import { CheckCircle2, KeyRound, Search, ShieldCheck } from "lucide-react";
import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { Alert, Button, Card, PageHeader, PageLoader, useLoad } from "../components/ui";
import { PublicLayout } from "../components/Layout";
import { api } from "../lib/api";
import { formatDateTime } from "../lib/format";
import type { Receipt } from "../lib/types";

export function ReceiptPage() {
  const { code } = useParams<{ code: string }>();
  const [manual, setManual] = useState("");
  const [manualCode, setManualCode] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const effectiveCode = manualCode ?? code ?? null;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const cleaned = manual.trim().toUpperCase();
    if (!cleaned) return;
    setError(null);
    setManualCode(cleaned);
  };

  return (
    <PublicLayout>
      <PageHeader
        title="Check a receipt"
        description="Enter a receipt code to see what a zero-knowledge presentation proved."
        action={
          <Link to="/" className="text-sm font-medium text-brand-700 hover:text-brand-800">
            ← Home
          </Link>
        }
      />

      <Card className="mb-6 p-5">
        <form onSubmit={submit} className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <div className="flex-1">
            <label htmlFor="receipt-code" className="mb-1.5 block text-sm font-medium text-slate-700">
              Receipt code
            </label>
            <input
              id="receipt-code"
              value={manual}
              onChange={(e) => setManual(e.target.value)}
              placeholder="PP-XXXX-XXXX-XXXX"
              maxLength={32}
              className="block w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm placeholder:text-slate-400 focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-600/20"
            />
          </div>
          <Button type="submit" disabled={!manual.trim()}>
            <Search className="h-4 w-4" aria-hidden />
            Check
          </Button>
        </form>
        {error && <div className="mt-3"><Alert>{error}</Alert></div>}
      </Card>

      {effectiveCode && (
        <ReceiptResult code={effectiveCode} onClear={() => { setManualCode(null); setError(null); }} />
      )}
      {!effectiveCode && (
        <Card className="p-8 text-center">
          <ShieldCheck className="mx-auto h-10 w-10 text-slate-300" aria-hidden />
          <h3 className="mt-3 font-semibold text-slate-900">Receipts are proof of verification</h3>
          <p className="mx-auto mt-1 max-w-md text-sm text-slate-500">
            Each time a zero-knowledge proof is verified, a short receipt code is created. It records
            what was proven and when, but never the holder&apos;s identity or data.
          </p>
        </Card>
      )}
    </PublicLayout>
  );
}

function ReceiptResult({ code, onClear }: { code: string; onClear: () => void }) {
  const { data, error, loading } = useLoad(() => api.get<Receipt>(`/receipts/${encodeURIComponent(code)}`), [code]);

  if (loading) return <PageLoader />;
  if (error) {
    return (
      <Card className="p-6">
        <Alert tone="error">{error}</Alert>
        <Button variant="secondary" className="mt-4" onClick={onClear}>
          Try another code
        </Button>
      </Card>
    );
  }
  if (!data) return null;

  return (
    <div className="space-y-5">
      <Card className="overflow-hidden">
        <div className="border-b border-slate-100 bg-slate-50 px-6 py-5">
          <div className="flex items-center gap-3">
            <div className="grid h-10 w-10 place-items-center rounded-full bg-emerald-50 text-emerald-600">
              <CheckCircle2 className="h-6 w-6" aria-hidden />
            </div>
            <div>
              <p className="text-sm font-medium text-slate-500">Receipt code</p>
              <p className="font-mono text-lg font-semibold text-slate-900">{data.receipt_code}</p>
            </div>
          </div>
        </div>
        <dl className="grid grid-cols-2 gap-x-6 gap-y-4 p-6 text-sm">
          <dt className="text-slate-500">Verified at</dt>
          <dd className="font-medium text-slate-900">{formatDateTime(data.verified_at)}</dd>
          <dt className="text-slate-500">Request</dt>
          <dd className="font-medium text-slate-900">{data.request.name}</dd>
          <dt className="text-slate-500">Verifier</dt>
          <dd className="font-medium text-slate-900">{data.request.verifier}</dd>
          <dt className="text-slate-500">Credential type</dt>
          <dd className="font-medium text-slate-900">{data.request.credential_type}</dd>
          <dt className="text-slate-500">Issuer</dt>
          <dd className="font-medium text-slate-900">{data.request.issuer}</dd>
          <dt className="text-slate-500">Conditions proven</dt>
          <dd className="font-medium text-slate-900">{data.request.conditions.length}</dd>
        </dl>
        {data.request.conditions.length > 0 && (
          <div className="border-t border-slate-100 px-6 py-4">
            <h4 className="flex items-center gap-1.5 font-medium text-slate-700">
              <ShieldCheck className="h-4 w-4" aria-hidden /> Proven conditions
            </h4>
            <ul className="mt-2 space-y-1 text-sm text-slate-600" role="list">
              {data.request.conditions.map((c) => (
                <li key={c} className="flex items-center gap-2">
                  <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-500" aria-hidden />
                  {c}
                </li>
              ))}
            </ul>
          </div>
        )}
      </Card>
      <Card className="p-5">
        <div className="flex items-start gap-3">
          <KeyRound className="mt-0.5 h-5 w-5 text-slate-400" aria-hidden />
          <div>
            <h3 className="font-semibold text-slate-900">This receipt proves nothing about the holder</h3>
            <p className="mt-1 text-sm text-slate-600">
              A zero-knowledge proof shows only that a condition holds. It reveals no name, no
              attribute value and no identifier. The verifier can confirm this code is genuine, but
              cannot tell who presented it or which credential was used.
            </p>
          </div>
        </div>
      </Card>
      <Button variant="secondary" onClick={onClear}>
        Check another receipt
      </Button>
    </div>
  );
}