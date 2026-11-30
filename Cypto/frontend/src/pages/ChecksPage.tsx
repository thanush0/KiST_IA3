import { Ban, Plus } from "lucide-react";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";
import { QrImage } from "../components/QrImage";
import {
  Alert, Badge, Button, Card, CopyButton, EmptyState, Input, PageHeader, PageLoader, Select,
  useLoad, useToast,
} from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { STATUS_LABELS } from "../lib/checks";
import { formatDateTime } from "../lib/format";
import type { CheckStatus, MerchantCheck, MerchantProfile, VerificationRequest } from "../lib/types";

const PAGE = 20;
const TONE: Record<CheckStatus, "green" | "amber" | "red" | "slate" | "brand"> = {
  PENDING: "brand", ELIGIBLE: "green", NOT_ELIGIBLE: "amber", CANCELLED: "slate", EXPIRED: "slate",
};
const TTLS = [[300, "5 minutes"], [600, "10 minutes"], [1800, "30 minutes"], [3600, "1 hour"]] as const;

export function ChecksPage() {
  const toast = useToast();
  const me = useLoad(() => api.get<{ merchant: MerchantProfile }>("/merchants/me"));
  const rules = useLoad(() => api.get<{ requests: VerificationRequest[] }>("/verifier/requests"));
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const list = useLoad(
    () =>
      api.get<{ checks: MerchantCheck[]; total: number }>(
        `/verifier/checks?limit=${PAGE}&offset=${offset}${status ? `&status=${status}` : ""}`,
      ),
    [status, offset],
  );
  const [rule, setRule] = useState("");
  const [reference, setReference] = useState("");
  const [ttl, setTtl] = useState(600);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<{ url: string; id: string } | null>(null);

  const hasPending = list.data?.checks.some((c) => c.status === "PENDING") ?? false;
  useEffect(() => {
    if (!hasPending) return;
    const timer = window.setInterval(() => void list.reload(true), 5000);
    return () => window.clearInterval(timer);
  }, [hasPending, list]);

  if (me.loading) return <PageLoader />;
  const approved = me.data?.merchant.status === "APPROVED";
  const active = (rules.data?.requests ?? []).filter((r) => r.active);

  const create = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await api.post<{ check: MerchantCheck; verify_url: string }>("/verifier/checks", {
        request_id: rule || active[0]?.id,
        reference: reference || undefined,
        ttl_seconds: ttl,
      });
      setCreated({ url: res.verify_url, id: res.check.id });
      setReference("");
      setOffset(0);
      void list.reload(true);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const cancel = async (c: MerchantCheck) => {
    try {
      await api.post(`/verifier/checks/${c.id}/cancel`);
      toast("Request cancelled");
      void list.reload(true);
    } catch (err) {
      toast(errorMessage(err), "error");
    }
  };

  const total = list.data?.total ?? 0;
  return (
    <>
      <PageHeader title="Eligibility checks"
        description="Each check is one expiring, single-use request for one student. You receive only Eligible or Not eligible." />
      {!approved && (
        <div className="mb-5">
          <Alert tone="info">
            Your business is not approved, so you cannot create checks.{" "}
            <Link to="/app/merchant" className="font-medium underline">See status</Link>
          </Alert>
        </div>
      )}
      <Card className="mb-6 p-5">
        <h2 className="font-semibold text-slate-900">New check</h2>
        <form onSubmit={create} className="mt-4 grid gap-4 sm:grid-cols-3">
          <Select label="Rule" value={rule} onChange={(e) => setRule(e.target.value)} disabled={!approved}>
            {active.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
          </Select>
          <Input label="Your reference (optional)" maxLength={64} pattern="[A-Za-z0-9._:\-]*"
            value={reference} onChange={(e) => setReference(e.target.value)}
            hint="An order id. Letters, digits . _ : -" disabled={!approved} />
          <Select label="Valid for" value={ttl} onChange={(e) => setTtl(Number(e.target.value))} disabled={!approved}>
            {TTLS.map(([s, label]) => <option key={s} value={s}>{label}</option>)}
          </Select>
          <div className="sm:col-span-3">
            {error && <div className="mb-3"><Alert>{error}</Alert></div>}
            <Button type="submit" loading={busy} disabled={!approved || active.length === 0}>
              <Plus className="h-4 w-4" aria-hidden /> Create check
            </Button>
            {approved && active.length === 0 && (
              <span className="ml-3 text-sm text-slate-500">
                Create a rule under <Link className="underline" to="/app/verifier">Rules</Link> first.
              </span>
            )}
          </div>
        </form>
        {created && (
          <div className="mt-5 flex flex-wrap items-center gap-5 rounded-lg bg-slate-50 p-4">
            <QrImage value={created.url} label="Check link" size={120} />
            <div className="min-w-0 flex-1 space-y-2 text-sm">
              <p className="text-slate-600">Give this link to the student. It works once and expires.</p>
              <p className="break-all font-mono text-xs text-slate-700">{created.url}</p>
              <CopyButton value={created.url} label="Copy link" />
            </div>
          </div>
        )}
      </Card>

      <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
        <h2 className="font-semibold text-slate-900">History</h2>
        <div className="w-48">
          <Select label="Show" value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0); }}>
            <option value="">All</option>
            {(Object.keys(STATUS_LABELS) as CheckStatus[]).map((s) => (
              <option key={s} value={s}>{STATUS_LABELS[s]}</option>
            ))}
          </Select>
        </div>
      </div>
      {list.loading && !list.data ? <PageLoader /> : list.error ? <Alert>{list.error}</Alert> :
        total === 0 ? (
          <EmptyState icon={<Ban className="h-6 w-6" />} title="No checks yet">
            Checks you create appear here with their outcome.
          </EmptyState>
        ) : (
          <Card>
            <ul role="list" className="divide-y divide-slate-100">
              {list.data?.checks.map((c) => (
                <li key={c.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
                  <div className="min-w-0">
                    <p className="flex flex-wrap items-center gap-2 font-medium text-slate-900">
                      {c.rule.name}
                      <Badge tone={TONE[c.status]}>{STATUS_LABELS[c.status]}</Badge>
                    </p>
                    <p className="text-xs text-slate-500">
                      {c.reference ? `Ref ${c.reference} · ` : ""}created {formatDateTime(c.created_at)}
                      {c.status === "PENDING" ? ` · expires ${formatDateTime(c.expires_at)}` : ""}
                    </p>
                    {c.reason_label && <p className="text-xs text-slate-600">{c.reason_label}</p>}
                  </div>
                  {c.status === "PENDING" && (
                    <Button variant="secondary" size="sm" onClick={() => void cancel(c)}>Cancel</Button>
                  )}
                </li>
              ))}
            </ul>
            <div className="flex items-center justify-between border-t border-slate-100 px-5 py-3 text-sm text-slate-500">
              <span>{offset + 1}–{Math.min(offset + PAGE, total)} of {total}</span>
              <span className="flex gap-2">
                <Button variant="secondary" size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Previous</Button>
                <Button variant="secondary" size="sm" disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}>Next</Button>
              </span>
            </div>
          </Card>
        )}
    </>
  );
}
