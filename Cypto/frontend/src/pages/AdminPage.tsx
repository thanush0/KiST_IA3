import { useState } from "react";
import {
  Alert, Badge, Button, Card, EmptyState, Input, Modal, PageHeader, PageLoader,
  Select, Textarea, useLoad, useToast,
} from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { formatDate } from "../lib/format";
import type { AdminMerchant, MerchantStatus } from "../lib/types";
import { MerchantStatusBadge } from "./MerchantPage";

type Action = "approve" | "reject" | "suspend" | "reactivate";
type Tab = "overview" | "colleges" | "domains" | "merchants" | "users" | "audit";

/** Which actions the backend's state machine allows from each status. */
export const ACTIONS: Record<MerchantStatus, Action[]> = {
  PENDING_VERIFICATION: ["approve", "reject"],
  UNDER_REVIEW: [],
  APPROVED: ["suspend"],
  SUSPENDED: ["reactivate"],
  REJECTED: [],
};
const NEEDS_REASON: Action[] = ["reject", "suspend"];
const STATUSES = ["PENDING_VERIFICATION", "APPROVED", "REJECTED", "SUSPENDED"];
const PAGE_SIZE = 20;

function ListPager({
  total,
  offset,
  limit = PAGE_SIZE,
  onOffsetChange,
}: {
  total: number;
  offset: number;
  limit?: number;
  onOffsetChange: (next: number) => void;
}) {
  if (total <= limit) return null;
  const page = Math.floor(offset / limit) + 1;
  const pages = Math.ceil(total / limit);
  return (
    <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
      <p className="text-sm text-slate-500">
        Showing {offset + 1}–{Math.min(offset + limit, total)} of {total}
      </p>
      <div className="flex items-center gap-2">
        <Button size="sm" variant="secondary" disabled={offset === 0} onClick={() => onOffsetChange(Math.max(0, offset - limit))}>
          Previous
        </Button>
        <span className="text-sm tabular-nums text-slate-500">Page {page} of {pages}</span>
        <Button size="sm" variant="secondary" disabled={offset + limit >= total} onClick={() => onOffsetChange(offset + limit)}>
          Next
        </Button>
      </div>
    </div>
  );
}

interface AdminCollege {
  id: string; name: string; email: string; website: string; college_type: string;
  status: MerchantStatus; status_reason: string | null; created_at: string;
  credentials: { offered: number; active: number; revoked: number };
}
interface AdminDomain {
  id: string;
  domain: string;
  status: "PENDING" | "APPROVED" | "REJECTED";
  status_reason: string | null;
  college: { id: string; name: string };
  reviewed_at: string | null;
  created_at: string;
}
interface AdminUser {
  id: string; email: string; name: string; role: string; email_verified: boolean;
  issuer_id: string | null; college: { id: string; name: string } | null;
  has_identity: boolean; created_at: string; suspended_at: string | null;
  suspended_reason: string | null;
}
interface AuditEntry {
  id: string; action: string; target_type: string; target_id: string | null;
  detail: Record<string, unknown>; admin: string | null; created_at: string;
}
interface Stats {
  colleges: { total: number; pending: number; approved: number; rejected: number; suspended: number };
  credentials_issued: number; students: number; merchants: number;
  merchants_pending: number; verification_requests: number;
}

export function AdminPage() {
  const [tab, setTab] = useState<Tab>("overview");
  const stats = useLoad(() => api.get<Stats>("/admin/stats"), []);
  const tabs: { id: Tab; label: string }[] = [
    { id: "overview", label: "Overview" }, { id: "colleges", label: "Colleges" },
    { id: "domains", label: "Email domains" }, { id: "merchants", label: "Merchants" },
    { id: "users", label: "Users" },
    { id: "audit", label: "Audit log" },
  ];
  return (
    <>
      <PageHeader title="Platform administration" description="Review colleges and their email domains, approve merchants, manage account access, and inspect platform activity." />
      <div className="mb-6 flex flex-wrap gap-2" role="tablist" aria-label="Administration sections">
        {tabs.map((item) => <Button key={item.id} size="sm" variant={tab === item.id ? "primary" : "secondary"}
          role="tab" aria-selected={tab === item.id} onClick={() => setTab(item.id)}>{item.label}</Button>)}
      </div>
      {tab === "overview" && <OverviewPanel stats={stats} />}
      {tab === "colleges" && <CollegeReviewPanel />}
      {tab === "domains" && <DomainReviewPanel />}
      {tab === "merchants" && <MerchantReviewPanel />}
      {tab === "users" && <UserManagementPanel />}
      {tab === "audit" && <AuditPanel />}
    </>
  );
}

function OverviewPanel({ stats }: { stats: { data: Stats | null; loading: boolean; error: string | null } }) {
  if (stats.loading && !stats.data) return <PageLoader />;
  if (stats.error) return <Alert>{stats.error}</Alert>;
  const data = stats.data;
  if (!data) return null;
  const cards = [
    ["Students", data.students], ["Merchants", data.merchants],
    ["Credentials issued", data.credentials_issued], ["Verification rules", data.verification_requests],
    ["Colleges pending", data.colleges.pending], ["Merchants pending", data.merchants_pending],
  ];
  return <>
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
      {cards.map(([label, value]) => <Card key={String(label)} className="p-5">
        <p className="text-sm text-slate-500">{label}</p><p className="mt-2 text-2xl font-semibold text-slate-900">{value}</p>
      </Card>)}
    </div>
    <Card className="mt-5 p-5">
      <h2 className="font-semibold text-slate-900">College account status</h2>
      <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-5">
        {Object.entries(data.colleges).map(([label, value]) => <div key={label}>
          <p className="text-xs capitalize text-slate-500">{label}</p><p className="text-xl font-semibold">{value}</p>
        </div>)}
      </div>
    </Card>
  </>;
}

function MerchantReviewPanel() {
  const toast = useToast();
  const [status, setStatus] = useState("PENDING_VERIFICATION");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const list = useLoad(() => {
    const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(offset) });
    if (status) params.set("status", status);
    if (query.trim()) params.set("q", query.trim());
    return api.get<{ merchants: AdminMerchant[]; total: number }>(`/admin/merchants?${params}`);
  }, [status, query, offset]);
  const [pending, setPending] = useState<{ merchant: AdminMerchant; action: Action } | null>(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const run = async () => {
    if (!pending) return;
    setBusy(true); setError(null);
    try {
      await api.post(`/admin/merchants/${pending.merchant.id}/${pending.action}`, { reason });
      toast(`Merchant ${pending.action === "approve" ? "approved" : pending.action === "reject" ? "rejected" : pending.action === "suspend" ? "suspended" : "reactivated"}`); setPending(null); setReason("");
      setOffset(0);
      void list.reload(true);
    } catch (err) { setError(errorMessage(err)); } finally { setBusy(false); }
  };
  return <>
    <div className="mb-4 grid gap-3 sm:grid-cols-2">
      <Input label="Search business or email" value={query} onChange={(e) => { setQuery(e.target.value); setOffset(0); }} placeholder="Search merchants" />
      <Select label="Status" value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0); }}>
        <option value="">All</option>{STATUSES.map((s) => <option key={s} value={s}>{s.replace(/_/g, " ").toLowerCase()}</option>)}
      </Select>
    </div>
    {list.loading && !list.data ? <PageLoader /> : list.error ? <Alert>{list.error}</Alert> :
      !list.data?.merchants.length ? <EmptyState icon={null} title="No merchants">Nothing matches this filter.</EmptyState> :
      <div className="space-y-3">{list.data.merchants.map((m) => <Card key={m.id} className="p-5">
        <div className="flex flex-wrap items-start justify-between gap-3"><div className="min-w-0">
          <h3 className="font-semibold text-slate-900">{m.business_name} <MerchantStatusBadge status={m.status} /></h3>
          <p className="text-sm text-slate-600">{m.category} · {m.website}</p>
          <p className="text-sm text-slate-500">{m.owner.name} · {m.email} · registered {formatDate(m.created_at)}</p>
          {m.description && <p className="mt-1 text-sm text-slate-600">{m.description}</p>}
          <p className="mt-1 text-xs text-slate-500">{m.rules} rules · {m.checks} checks{m.status_reason ? ` · reason: ${m.status_reason}` : ""}</p>
        </div><div className="flex gap-2">{ACTIONS[m.status].map((a) => <Button key={a} size="sm" variant={a === "approve" || a === "reactivate" ? "primary" : "secondary"}
          onClick={() => { setPending({ merchant: m, action: a }); setReason(""); setError(null); }}>{a[0].toUpperCase() + a.slice(1)}</Button>)}</div></div>
      </Card>)}</div>}
    {list.data && <ListPager total={list.data.total} offset={offset} onOffsetChange={setOffset} />}
    <Modal open={pending !== null} title={pending ? `${pending.action} ${pending.merchant.business_name}?` : ""} onClose={() => setPending(null)}>
      {error && <Alert>{error}</Alert>}<Textarea label={pending && NEEDS_REASON.includes(pending.action) ? "Reason (required)" : "Note (optional)"} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} />
      <div className="mt-4 flex justify-end gap-3"><Button variant="secondary" onClick={() => setPending(null)}>Cancel</Button>
        <Button loading={busy} onClick={() => void run()} disabled={!!pending && NEEDS_REASON.includes(pending.action) && !reason.trim()}>Confirm</Button></div>
    </Modal>
  </>;
}

function CollegeReviewPanel() {
  const toast = useToast();
  const [status, setStatus] = useState("PENDING_VERIFICATION");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const list = useLoad(() => {
    const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(offset) });
    if (status) params.set("status", status);
    if (query.trim()) params.set("q", query.trim());
    return api.get<{ colleges: AdminCollege[]; total: number }>(`/admin/colleges?${params}`);
  }, [status, query, offset]);
  const [pending, setPending] = useState<{ college: AdminCollege; action: Action } | null>(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const run = async () => {
    if (!pending) return;
    setBusy(true); setError(null);
    try {
      await api.post(`/admin/colleges/${pending.college.id}/${pending.action}`, { reason });
      toast(`College ${pending.action === "approve" ? "approved" : pending.action === "reject" ? "rejected" : pending.action === "suspend" ? "suspended" : "reactivated"}`); setPending(null); setReason(""); setOffset(0); void list.reload(true);
    } catch (err) { setError(errorMessage(err)); } finally { setBusy(false); }
  };
  return <>
    <div className="mb-4 grid gap-3 sm:grid-cols-2">
      <Input label="Search college or email" value={query} onChange={(e) => { setQuery(e.target.value); setOffset(0); }} placeholder="Search colleges" />
      <Select label="Status" value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0); }}>
        <option value="">All</option>{STATUSES.map((s) => <option key={s} value={s}>{s.replace(/_/g, " ").toLowerCase()}</option>)}
      </Select>
    </div>
    {list.loading && !list.data ? <PageLoader /> : list.error ? <Alert>{list.error}</Alert> :
      !list.data?.colleges.length ? <EmptyState icon={null} title="No colleges">Nothing matches this filter.</EmptyState> :
      <div className="space-y-3">{list.data.colleges.map((c) => <Card key={c.id} className="p-5">
        <div className="flex flex-wrap items-start justify-between gap-3"><div>
          <h3 className="font-semibold text-slate-900">{c.name} <Badge tone={c.status === "APPROVED" ? "green" : c.status === "REJECTED" || c.status === "SUSPENDED" ? "red" : "amber"}>{c.status.replace(/_/g, " ")}</Badge></h3>
          <p className="text-sm text-slate-600">{c.college_type} · {c.email}</p><p className="text-sm text-slate-500">{c.website} · registered {formatDate(c.created_at)}</p>
          <p className="mt-1 text-xs text-slate-500">{c.credentials.active} active · {c.credentials.offered} offered · {c.credentials.revoked} revoked{c.status_reason ? ` · ${c.status_reason}` : ""}</p>
        </div><div className="flex gap-2">{ACTIONS[c.status].map((a) => <Button key={a} size="sm" variant={a === "approve" || a === "reactivate" ? "primary" : "secondary"}
          onClick={() => { setPending({ college: c, action: a }); setReason(""); setError(null); }}>{a[0].toUpperCase() + a.slice(1)}</Button>)}</div></div>
      </Card>)}</div>}
    {list.data && <ListPager total={list.data.total} offset={offset} onOffsetChange={setOffset} />}
    <Modal open={pending !== null} title={pending ? `${pending.action} ${pending.college.name}?` : ""} onClose={() => setPending(null)}>
      {error && <Alert>{error}</Alert>}<Textarea label={pending && NEEDS_REASON.includes(pending.action) ? "Reason (required)" : "Note (optional)"} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} />
      <div className="mt-4 flex justify-end gap-3"><Button variant="secondary" onClick={() => setPending(null)}>Cancel</Button>
        <Button loading={busy} onClick={() => void run()} disabled={!!pending && NEEDS_REASON.includes(pending.action) && !reason.trim()}>Confirm</Button></div>
    </Modal>
  </>;
}

function DomainReviewPanel() {
  const toast = useToast();
  const [status, setStatus] = useState("PENDING");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const list = useLoad(() => {
    const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(offset) });
    if (status) params.set("status", status);
    if (query.trim()) params.set("q", query.trim());
    return api.get<{ domains: AdminDomain[]; total: number }>(`/admin/college-domains?${params}`);
  }, [status, query, offset]);
  const [pending, setPending] = useState<{ domain: AdminDomain; action: "approve" | "reject" } | null>(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const run = async () => {
    if (!pending) return;
    setBusy(true);
    setError(null);
    try {
      await api.post(`/admin/college-domains/${pending.domain.id}/${pending.action}`, { reason });
      toast(pending.action === "approve" ? "Email domain approved" : "Email domain rejected");
      setPending(null);
      setReason("");
      setOffset(0);
      void list.reload(true);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return <>
    <div className="mb-4">
      <Alert tone="info">
        Domain approval and college issuer approval are separate reviews. Students can register only
        after both the exact email domain and its owning college are approved.
      </Alert>
    </div>
    <div className="mb-4 grid gap-3 sm:grid-cols-2">
      <Input label="Search domain or college" value={query} onChange={(e) => { setQuery(e.target.value); setOffset(0); }} placeholder="Search domains" />
      <Select label="Domain status" value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0); }}>
        <option value="PENDING">Pending review</option>
        <option value="APPROVED">Approved</option>
        <option value="REJECTED">Rejected</option>
        <option value="">All statuses</option>
      </Select>
    </div>
    {list.loading && !list.data ? <PageLoader /> : list.error ? <Alert>{list.error}</Alert> :
      !list.data?.domains.length ? <EmptyState icon={null} title="No email domains">No domains match this filter.</EmptyState> :
      <div className="space-y-3">{list.data.domains.map((item) => <Card key={item.id} className="p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h3 className="font-semibold text-slate-900">@{item.domain} <Badge tone={item.status === "APPROVED" ? "green" : item.status === "REJECTED" ? "red" : "amber"}>{item.status}</Badge></h3>
            <p className="mt-1 text-sm text-slate-600">{item.college.name}</p>
            <p className="text-xs text-slate-500">Submitted {formatDate(item.created_at)}{item.reviewed_at ? ` · reviewed ${formatDate(item.reviewed_at)}` : ""}</p>
            {item.status_reason && <p className="mt-1 text-sm text-slate-500">Reason: {item.status_reason}</p>}
          </div>
          {item.status === "PENDING" && <div className="flex gap-2">
            <Button size="sm" onClick={() => { setPending({ domain: item, action: "approve" }); setReason(""); setError(null); }}>Approve</Button>
            <Button size="sm" variant="secondary" onClick={() => { setPending({ domain: item, action: "reject" }); setReason(""); setError(null); }}>Reject</Button>
          </div>}
        </div>
      </Card>)}</div>}
    {list.data && <ListPager total={list.data.total} offset={offset} onOffsetChange={setOffset} />}
    <Modal open={pending !== null} title={pending ? `${pending.action === "approve" ? "Approve" : "Reject"} @${pending.domain.domain}?` : "Review email domain"} onClose={() => setPending(null)}>
      {error && <Alert>{error}</Alert>}
      <Textarea
        label={pending?.action === "reject" ? "Reason (required)" : "Note (optional)"}
        value={reason}
        onChange={(e) => setReason(e.target.value)}
        maxLength={500}
      />
      <div className="mt-4 flex justify-end gap-3">
        <Button variant="secondary" onClick={() => setPending(null)} disabled={busy}>Cancel</Button>
        <Button loading={busy} onClick={() => void run()} disabled={!!pending && pending.action === "reject" && !reason.trim()}>
          Confirm
        </Button>
      </div>
    </Modal>
  </>;
}

function UserManagementPanel() {
  const toast = useToast();
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("false");
  const [offset, setOffset] = useState(0);
  const [target, setTarget] = useState<AdminUser | null>(null);
  const [linkTarget, setLinkTarget] = useState<AdminUser | null>(null);
  const [selectedIssuer, setSelectedIssuer] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const list = useLoad(() => {
    const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(offset) });
    if (filter !== "") params.set("suspended", filter);
    if (query.trim()) params.set("q", query.trim());
    return api.get<{ users: AdminUser[]; total: number }>(`/admin/users?${params}`);
  }, [filter, query, offset]);
  const approvedColleges = useLoad(
    () => api.get<{ colleges: AdminCollege[] }>("/admin/colleges?status=APPROVED&limit=200"),
    [],
  );
  const run = async () => {
    if (!target) return;
    setBusy(true); setError(null);
    try {
      await api.post(`/admin/users/${target.id}/${target.suspended_at ? "reactivate" : "suspend"}`, { reason });
      toast(target.suspended_at ? "User reactivated" : "User suspended"); setTarget(null); setReason(""); setOffset(0); void list.reload(true);
    } catch (err) { setError(errorMessage(err)); } finally { setBusy(false); }
  };
  const linkStudent = async () => {
    if (!linkTarget || !selectedIssuer) return;
    setBusy(true); setError(null);
    try {
      await api.post(`/admin/users/${linkTarget.id}/college-association`, { issuer_id: selectedIssuer });
      toast("Student linked to approved college");
      setLinkTarget(null); setSelectedIssuer(""); setOffset(0); void list.reload(true);
    } catch (err) { setError(errorMessage(err)); } finally { setBusy(false); }
  };
  return <>
    <div className="mb-4 grid gap-3 sm:grid-cols-2"><Input label="Search name or email" value={query} onChange={(e) => { setQuery(e.target.value); setOffset(0); }} placeholder="Search accounts" />
      <Select label="Account status" value={filter} onChange={(e) => { setFilter(e.target.value); setOffset(0); }}><option value="false">Active accounts</option><option value="true">Suspended accounts</option><option value="">All accounts</option></Select></div>
    {list.loading && !list.data ? <PageLoader /> : list.error ? <Alert>{list.error}</Alert> :
      !list.data?.users.length ? <EmptyState icon={null} title="No accounts">No users match this search.</EmptyState> :
      <div className="space-y-3">{list.data.users.map((u) => <Card key={u.id} className="p-4">
        <div className="flex flex-wrap items-center justify-between gap-3"><div>
          <p className="font-semibold text-slate-900">{u.name} <Badge tone={u.suspended_at ? "red" : "green"}>{u.suspended_at ? "Suspended" : "Active"}</Badge></p>
          <p className="text-sm text-slate-600">{u.email} · {u.role}</p><p className="text-xs text-slate-500">Joined {formatDate(u.created_at)} · email {u.email_verified ? "verified" : "unverified"}</p>
          {u.role === "student" && <p className="text-xs text-slate-500">College: {u.college?.name ?? "Not linked"}</p>}
          {u.suspended_reason && <p className="mt-1 text-xs text-red-700">Reason: {u.suspended_reason}</p>}
        </div><div className="flex flex-wrap gap-2">
          {u.role === "student" && !u.issuer_id && <Button size="sm" variant="secondary" onClick={() => { setLinkTarget(u); setSelectedIssuer(approvedColleges.data?.colleges[0]?.id ?? ""); setError(null); }}>Link college</Button>}
          {u.role !== "admin" && <Button size="sm" variant={u.suspended_at ? "primary" : "danger"} onClick={() => { setTarget(u); setReason(""); setError(null); }}>{u.suspended_at ? "Reactivate" : "Suspend"}</Button>}
        </div></div>
      </Card>)}</div>}
    {list.data && <ListPager total={list.data.total} offset={offset} onOffsetChange={setOffset} />}
    <Modal open={target !== null} title={target ? `${target.suspended_at ? "Reactivate" : "Suspend"} ${target.name}?` : ""} onClose={() => setTarget(null)}>
      {error && <Alert>{error}</Alert>}<Textarea label={target?.suspended_at ? "Note (optional)" : "Reason (required)"} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} />
      <div className="mt-4 flex justify-end gap-3"><Button variant="secondary" onClick={() => setTarget(null)}>Cancel</Button><Button loading={busy} variant={target?.suspended_at ? "primary" : "danger"} onClick={() => void run()} disabled={!!target && !target.suspended_at && !reason.trim()}>Confirm</Button></div>
    </Modal>
    <Modal open={linkTarget !== null} title={linkTarget ? `Link ${linkTarget.name} to a college` : "Link student to college"} onClose={() => { setLinkTarget(null); setError(null); }}>
      {error && <Alert>{error}</Alert>}
      <p className="mb-3 text-sm text-slate-600">The server accepts this action only when the student's exact email domain is approved for the selected approved college. This association cannot be changed after it is set.</p>
      {approvedColleges.error && <Alert>{approvedColleges.error}</Alert>}
      <Select label="Approved college" value={selectedIssuer} onChange={(e) => setSelectedIssuer(e.target.value)}>
        <option value="">Select a college</option>
        {(approvedColleges.data?.colleges ?? []).map((college) => <option key={college.id} value={college.id}>{college.name}</option>)}
      </Select>
      {approvedColleges.data?.colleges.length === 0 && <p className="mt-2 text-sm text-slate-500">No approved colleges are available.</p>}
      <div className="mt-4 flex justify-end gap-3"><Button variant="secondary" onClick={() => { setLinkTarget(null); setError(null); }}>Cancel</Button><Button loading={busy} onClick={() => void linkStudent()} disabled={!selectedIssuer || !approvedColleges.data?.colleges.some((college) => college.id === selectedIssuer)}>Link student</Button></div>
    </Modal>
  </>;
}

function AuditPanel() {
  const [offset, setOffset] = useState(0);
  const list = useLoad(() => api.get<{ entries: AuditEntry[]; total: number }>(`/admin/audit-log?limit=${PAGE_SIZE}&offset=${offset}`), [offset]);
  if (list.loading && !list.data) return <PageLoader />;
  if (list.error) return <Alert>{list.error}</Alert>;
  if (!list.data?.entries.length) return <EmptyState icon={null} title="No audit events">Administrative actions will appear here.</EmptyState>;
  return <>
    <div className="space-y-2">{list.data.entries.map((entry) => <Card key={entry.id} className="p-4">
      <div className="flex flex-wrap justify-between gap-2"><div><p className="font-medium text-slate-900">{entry.action}</p><p className="text-sm text-slate-500">{entry.target_type} · {entry.admin ?? "Unknown admin"}</p>
        <p className="mt-1 text-xs text-slate-500">{JSON.stringify(entry.detail)}</p></div><time className="text-xs text-slate-500">{formatDate(entry.created_at)}</time></div>
    </Card>)}</div>
    <ListPager total={list.data.total} offset={offset} onOffsetChange={setOffset} />
  </>;
}
