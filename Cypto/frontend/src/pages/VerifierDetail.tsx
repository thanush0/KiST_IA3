import { QrCode, Share2 } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Alert, Badge, Button, Card, CopyButton, EmptyState, PageHeader, PageLoader, useLoad, useToast } from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { formatDateTime } from "../lib/format";
import type { Presentation, VerificationRequest } from "../lib/types";

export function VerifierDetail() {
  const { id } = useParams<{ id: string }>();
  const { data, error, loading, reload } = useLoad(() => api.get<{
    request: VerificationRequest;
    presentations: Presentation[];
  }>(`/verifier/requests/${id}`));
  const toast = useToast();

  const [copyId, setCopyId] = useState(false);

  const toggleActive = async () => {
    if (!data?.request) return;
    try {
      await api.patch(`/verifier/requests/${id}`, { active: !data.request.active });
      toast(data.request.active ? "Closed" : "Opened");
      void reload(true);
    } catch (err) {
      toast(errorMessage(err), "error");
    }
  };

  if (!id) return <Alert>Invalid request ID</Alert>;
  if (loading && !data) return <PageLoader />;
  if (error || !data) return <Alert>{error ?? "Request not found"}</Alert>;

  const request = data.request;
  const presentations = data.presentations;

  return (
    <>
      <PageHeader
        title={request.name}
        description={request.description}
        action={
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="sm" onClick={toggleActive}>
              {request.active ? "Close request" : "Open request"}
            </Button>
            <Link to="/app/verifier" className="text-sm font-medium text-brand-700 hover:text-brand-800">
              Back to list
            </Link>
          </div>
        }
      />

      <Card className="mb-6 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <h3 className="font-semibold text-slate-900">Share this verification</h3>
            <Badge tone={request.active ? "green" : "slate"}>{request.active ? "Open" : "Closed"}</Badge>
            <Badge tone="brand">{request.presentation_count} presentations</Badge>
            {request.single_use && <Badge tone="amber">Single-use</Badge>}
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <CopyButton value={verifyLink(id)} label="Copy link" />
            <Link
              to={`/verify/${id}`}
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-brand-700"
              target="_blank"
              rel="noopener noreferrer"
            >
              <QrCode className="h-3.5 w-3.5" aria-hidden />
              Open as holder
            </Link>
          </div>
        </div>
        <div className="mt-4 grid grid-cols-2 gap-x-6 gap-y-2 text-sm">
          <dt className="text-slate-500">Credential type</dt>
          <dd className="font-medium text-slate-900">{request.schema.name}</dd>
          <dt className="text-slate-500">Issuer</dt>
          <dd className="font-medium text-slate-900">{request.schema.issuer.name}</dd>
          <dt className="text-slate-500">Created</dt>
          <dd className="font-medium text-slate-900">{formatDateTime(request.created_at)}</dd>
          <dt className="text-slate-500">Request ID</dt>
          <dd className="flex items-center gap-2 font-mono text-slate-600 truncate max-w-xs">
            {id}
            <button
              type="button"
              onClick={() => { navigator.clipboard.writeText(id); setCopyId(true); setTimeout(() => setCopyId(false), 1200); }}
              className="rounded p-1 text-slate-400 hover:text-slate-600"
              aria-label="Copy request ID"
            >
              {copyId ? <span className="text-emerald-600 text-xs">Copied</span> : <Share2 className="h-3.5 w-3.5" />}
            </button>
          </dd>
        </div>
        {request.predicates.length > 0 && (
          <div className="mt-4">
            <h4 className="flex items-center gap-1.5 font-medium text-slate-700">Conditions</h4>
            <ul className="mt-2 flex flex-wrap gap-2" role="list">
              {request.conditions.map((cond, i) => (
                <li key={i}><Badge tone="slate">{cond}</Badge></li>
              ))}
            </ul>
          </div>
        )}
      </Card>

      <Card className="p-5">
        <h3 className="font-semibold text-slate-900">Presentations</h3>
        {presentations.length === 0 && (
          <EmptyState
            icon={<QrCode className="h-6 w-6" />}
            title="No presentations yet"
            action={
              <Link
                to={`/verify/${id}`}
                className="text-sm font-medium text-brand-700 hover:text-brand-800"
                target="_blank"
                rel="noopener noreferrer"
              >
                Test it yourself
              </Link>
            }
          >
            Share the link above with holders. They will present a proof and it will appear here.
          </EmptyState>
        )}
        <div className="mt-4 space-y-3" role="list">
          {presentations.map((p) => (
            <div key={p.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 p-4">
              <div className="min-w-0">
                <p className="font-medium text-slate-900">{p.receipt_code}</p>
                <p className="text-sm text-slate-500">Verified {formatDateTime(p.verified_at)}</p>
              </div>
              <div className="flex shrink-0 items-center gap-2">
                <button
                  type="button"
                  onClick={() => navigator.clipboard.writeText(p.nullifier)}
                  className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-mono text-slate-600 hover:bg-slate-50"
                  title="Copy nullifier"
                >
                  {p.nullifier.slice(0, 24)}…
                </button>
                <Link
                  to={`/receipt/${p.receipt_code}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-sm font-medium text-brand-700 hover:text-brand-800"
                >
                  View receipt
                </Link>
              </div>
            </div>
          ))}
        </div>
      </Card>
    </>
  );
}

function verifyLink(requestId: string): string {
  return `${window.location.origin}/verify/${requestId}`;
}
