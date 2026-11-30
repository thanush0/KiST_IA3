import { Download, Plus, Settings, Trash2, Upload } from "lucide-react";
import { useState } from "react";
import type { FormEvent } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  Input,
  Modal,
  PageHeader,
  PageLoader,
  Select,
  StatusBadge,
  Textarea,
  useLoad,
  useToast,
} from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { bulkReportCsv, csvTemplate, downloadText } from "../lib/csv";
import { formatAttr, formatDate, formatDateTime, formatExpiry } from "../lib/format";
import type {
  AttrValue,
  BulkResult,
  FieldType,
  Invitation,
  InvitationStatus,
  IssuedCredential,
  IssuerProfile,
  Schema,
  SchemaField,
} from "../lib/types";

const FIELD_TYPES: { value: FieldType; label: string }[] = [
  { value: "number", label: "Whole number" },
  { value: "date", label: "Date" },
  { value: "boolean", label: "Yes / no" },
  { value: "string", label: "Text" },
];

const SELECT_CLASS =
  "rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-600/20";

interface ProfileForm {
  name: string;
  description: string;
  website: string;
}

function ProfileFields({
  form,
  onChange,
}: {
  form: ProfileForm;
  onChange: (form: ProfileForm) => void;
}) {
  return (
    <>
      <Input
        label="College name"
        readOnly
        value={form.name}
        hint="The name was verified during registration and cannot be changed here."
        onChange={() => undefined}
      />
      <Textarea
        label="Description"
        maxLength={500}
        value={form.description}
        onChange={(e) => onChange({ ...form, description: e.target.value })}
        placeholder="A brief description of your organisation"
      />
      <Input
        label="Website"
        type="url"
        maxLength={200}
        placeholder="https://example.org"
        value={form.website}
        onChange={(e) => onChange({ ...form, website: e.target.value })}
      />
    </>
  );
}

function EditProfileModal({
  issuer,
  onClose,
  onSaved,
}: {
  issuer: IssuerProfile;
  onClose: () => void;
  onSaved: () => void;
}) {
  const toast = useToast();
  const [form, setForm] = useState<ProfileForm>({
    name: issuer.name,
    description: issuer.description,
    website: issuer.website,
  });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.patch("/issuer", form);
      toast("Issuer profile updated");
      onSaved();
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };

  return (
    <Modal open title="Issuer profile" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {error && <Alert>{error}</Alert>}
        <ProfileFields form={form} onChange={setForm} />
        <div className="flex justify-end gap-3 pt-2">
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" loading={busy}>
            Save
          </Button>
        </div>
      </form>
    </Modal>
  );
}

const blankField = (): SchemaField => ({ name: "", label: "", type: "string" });

function SchemaModal({ onClose, onSaved }: { onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [fields, setFields] = useState<SchemaField[]>([blankField()]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const update = (index: number, patch: Partial<SchemaField>) =>
    setFields((list) => list.map((f, i) => (i === index ? { ...f, ...patch } : f)));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.post("/issuer/schemas", { name, description, fields });
      toast("Credential type created");
      onSaved();
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };

  return (
    <Modal open title="New credential type" onClose={onClose} wide>
      <form onSubmit={submit} className="space-y-5">
        {error && <Alert>{error}</Alert>}
        <Input
          label="Name"
          required
          minLength={2}
          maxLength={100}
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="e.g. Student ID"
        />
        <Textarea
          label="Description"
          maxLength={500}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="What this credential proves"
        />
        <fieldset className="space-y-3">
          <legend className="text-sm font-medium text-slate-700">Fields (1 to 4)</legend>
          {fields.map((field, i) => (
            <div
              key={i}
              className="grid items-end gap-2 rounded-lg border border-slate-200 p-3 sm:grid-cols-[1fr_1fr_auto_auto]"
            >
              <Input
                label="Key"
                placeholder="date_of_birth"
                required
                pattern="[a-z][a-z0-9_]{0,39}"
                title="Lowercase letters, digits and underscores, starting with a letter"
                maxLength={40}
                value={field.name}
                onChange={(e) => update(i, { name: e.target.value })}
              />
              <Input
                label="Label"
                placeholder="Date of birth"
                maxLength={60}
                value={field.label}
                onChange={(e) => update(i, { label: e.target.value })}
              />
              <Select
                label="Type"
                value={field.type}
                onChange={(e) => update(i, { type: e.target.value as FieldType })}
              >
                {FIELD_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>
                    {t.label}
                  </option>
                ))}
              </Select>
              <Button
                variant="ghost"
                aria-label="Remove field"
                onClick={() => setFields((list) => list.filter((_, n) => n !== i))}
                disabled={fields.length <= 1}
              >
                <Trash2 className="h-4 w-4" aria-hidden />
              </Button>
            </div>
          ))}
          {fields.length < 4 && (
            <Button variant="secondary" size="sm" onClick={() => setFields((l) => [...l, blankField()])}>
              <Plus className="h-3.5 w-3.5" aria-hidden /> Add field
            </Button>
          )}
          <p className="text-xs text-slate-500">
            Keys are used internally. Text fields can only be matched for equality in proofs;
            dates and numbers support ranges.
          </p>
        </fieldset>
        <div className="flex justify-end gap-3 pt-2">
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" loading={busy}>
            Create type
          </Button>
        </div>
      </form>
    </Modal>
  );
}

function attributeInput(field: SchemaField, value: AttrValue | undefined, set: (v: AttrValue) => void) {
  if (field.type === "boolean") {
    return (
      <label className="flex items-center gap-2 text-sm text-slate-700">
        <input type="checkbox" checked={value === true} onChange={(e) => set(e.target.checked)} />
        {field.label}
      </label>
    );
  }
  return (
    <Input
      label={field.label}
      type={field.type === "date" ? "date" : field.type === "number" ? "number" : "text"}
      required
      min={field.type === "number" ? 0 : undefined}
      step={field.type === "number" ? 1 : undefined}
      maxLength={200}
      value={value === undefined ? "" : String(value)}
      onChange={(e) =>
        set(field.type === "number" ? (e.target.value === "" ? "" : Number(e.target.value)) : e.target.value)
      }
    />
  );
}

function OfferModal({
  schemas,
  onClose,
  onIssued,
}: {
  schemas: Schema[];
  onClose: () => void;
  onIssued: (credential: IssuedCredential) => void;
}) {
  const [schemaId, setSchemaId] = useState(schemas[0]?.id ?? "");
  const [recipientEmail, setRecipientEmail] = useState("");
  const [recipientName, setRecipientName] = useState("");
  const [attributes, setAttributes] = useState<Record<string, AttrValue>>({});
  const [expiresOn, setExpiresOn] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const schema = schemas.find((s) => s.id === schemaId);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!schema) return;
    setBusy(true);
    setError(null);
    try {
      // Booleans have no "unset" state in the form; default them to false.
      const values: Record<string, AttrValue> = {};
      for (const f of schema.fields) {
        values[f.name] = attributes[f.name] ?? (f.type === "boolean" ? false : "");
      }
      const res = await api.post<{ credential: IssuedCredential }>("/issuer/credentials", {
        schema_id: schema.id,
        recipient_email: recipientEmail,
        recipient: recipientName.trim() || undefined,
        attributes: values,
        expires_on: expiresOn || null,
      });
      onIssued(res.credential);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };

  return (
    <Modal open title="Issue a credential" onClose={onClose} wide>
      <form onSubmit={submit} className="space-y-4">
        {error && <Alert>{error}</Alert>}
        <Select
          label="Credential type"
          required
          value={schemaId}
          onChange={(e) => {
            setSchemaId(e.target.value);
            setAttributes({});
          }}
        >
          {schemas.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </Select>
        <Input
          label="Student email"
          type="email"
          required
          maxLength={254}
          autoComplete="off"
          hint="An invitation link is emailed here. The student must sign in with this exact, verified address to claim it - they do not need an account yet."
          value={recipientEmail}
          onChange={(e) => setRecipientEmail(e.target.value)}
          placeholder="student@college.edu"
        />
        <Input
          label="Student name (optional)"
          hint="A note for you. It is not shown to verifiers."
          maxLength={200}
          value={recipientName}
          onChange={(e) => setRecipientName(e.target.value)}
        />
        {schema?.fields.map((field) => (
          <div key={field.name}>
            {attributeInput(field, attributes[field.name], (v) =>
              setAttributes((a) => ({ ...a, [field.name]: v })),
            )}
          </div>
        ))}
        <Input
          label="Expiry date (optional)"
          type="date"
          value={expiresOn}
          onChange={(e) => setExpiresOn(e.target.value)}
          hint="Leave empty for a credential that does not expire."
        />
        <div className="flex justify-end gap-3 pt-2">
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" loading={busy} disabled={!schema}>
            Issue and send invitation
          </Button>
        </div>
      </form>
    </Modal>
  );
}

const INVITATION_TONE: Record<InvitationStatus, "amber" | "green" | "slate" | "red"> = {
  pending: "amber",
  claimed: "green",
  cancelled: "slate",
  expired: "red",
};
const INVITATION_LABEL: Record<InvitationStatus, string> = {
  pending: "Invitation pending",
  claimed: "Claimed",
  cancelled: "Invitation cancelled",
  expired: "Invitation expired",
};

function InvitationSummary({ invitation }: { invitation: Invitation }) {
  return (
    <div className="space-y-1 text-xs text-slate-500">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={INVITATION_TONE[invitation.status]}>{INVITATION_LABEL[invitation.status]}</Badge>
        {invitation.status === "pending" && invitation.delivery_status === "failed" && (
          <Badge tone="red">Email not delivered</Badge>
        )}
      </div>
      <p className="truncate">Invited: {invitation.invited_email}</p>
      <p>
        {invitation.status === "claimed"
          ? `Claimed ${formatDateTime(invitation.claimed_at ?? invitation.created_at)}`
          : invitation.status === "cancelled"
            ? `Cancelled ${formatDateTime(invitation.cancelled_at ?? invitation.created_at)}`
            : `${invitation.status === "expired" ? "Expired" : "Expires"} ${formatDateTime(invitation.expires_at)}`}
      </p>
    </div>
  );
}

const ROW_TONE = { issued: "green", invalid: "red", duplicate: "amber", failed: "red" } as const;

function BulkModal({
  schemas,
  onClose,
  onDone,
}: {
  schemas: Schema[];
  onClose: () => void;
  onDone: () => void;
}) {
  const [schemaId, setSchemaId] = useState(schemas[0]?.id ?? "");
  const [expiresOn, setExpiresOn] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<BulkResult | null>(null);
  const schema = schemas.find((s) => s.id === schemaId);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!schema || !file) return;
    setBusy(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("schema_id", schema.id);
      if (expiresOn) form.append("expires_on", expiresOn);
      form.append("file", file);
      setResult(await api.upload<BulkResult>("/issuer/credentials/bulk", form));
      onDone();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  if (result) {
    const { summary } = result;
    return (
      <Modal open title="Bulk issuance results" onClose={onClose} wide>
        <div className="space-y-4">
          <p className="text-sm text-slate-700" role="status">
            {summary.issued} of {summary.total} rows issued · {summary.invalid} invalid ·{" "}
            {summary.duplicate} duplicate · {summary.failed} failed
          </p>
          <div className="max-h-80 overflow-auto rounded-lg border border-slate-200">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 bg-slate-50 text-xs text-slate-500">
                <tr>
                  <th className="px-3 py-2 font-medium">Row</th>
                  <th className="px-3 py-2 font-medium">Email</th>
                  <th className="px-3 py-2 font-medium">Result</th>
                  <th className="px-3 py-2 font-medium">Detail</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {result.rows.map((row) => (
                  <tr key={row.row}>
                    <td className="px-3 py-2 text-slate-500">{row.row}</td>
                    <td className="px-3 py-2">{row.email ?? "-"}</td>
                    <td className="px-3 py-2">
                      <Badge tone={ROW_TONE[row.status]}>{row.status}</Badge>
                    </td>
                    <td className="px-3 py-2 text-slate-600">
                      {row.error ??
                        (row.delivery === "failed" ? "Issued, but the email was not delivered" : "")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex justify-end gap-3">
            <Button
              variant="secondary"
              onClick={() => downloadText("bulk-issuance-report.csv", bulkReportCsv(result.rows))}
            >
              <Download className="h-4 w-4" aria-hidden />
              Download report
            </Button>
            <Button onClick={onClose}>Done</Button>
          </div>
        </div>
      </Modal>
    );
  }

  return (
    <Modal open title="Issue from a CSV file" onClose={onClose} wide>
      <form onSubmit={submit} className="space-y-4">
        {error && <Alert>{error}</Alert>}
        <Select
          label="Credential type"
          required
          value={schemaId}
          onChange={(e) => setSchemaId(e.target.value)}
        >
          {schemas.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </Select>
        {schema && (
          <div className="rounded-lg bg-slate-50 p-3 text-sm text-slate-600">
            <p>
              Columns: <code>email</code>, <code>name</code> (optional),{" "}
              {schema.fields.map((f, i) => (
                <span key={f.name}>
                  {i > 0 && ", "}
                  <code>{f.name}</code>
                </span>
              ))}
              . UTF-8, up to 200 rows and 256 KB.
            </p>
            <button
              type="button"
              className="mt-1 font-medium text-brand-700 hover:text-brand-800"
              onClick={() => downloadText(`${schema.name}-template.csv`, csvTemplate(schema.fields))}
            >
              Download a template
            </button>
          </div>
        )}
        <div>
          <label htmlFor="bulk-file" className="mb-1.5 block text-sm font-medium text-slate-700">
            CSV file
          </label>
          <input
            id="bulk-file"
            type="file"
            accept=".csv,text/csv"
            required
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            className="block w-full text-sm text-slate-700 file:mr-3 file:rounded-lg file:border-0 file:bg-slate-100 file:px-3 file:py-2 file:text-sm file:font-medium"
          />
        </div>
        <Input
          label="Expiry date (optional)"
          type="date"
          value={expiresOn}
          onChange={(e) => setExpiresOn(e.target.value)}
          hint="Applies to every credential in the file."
        />
        <div className="flex justify-end gap-3 pt-2">
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" loading={busy} disabled={!schema || !file}>
            <Upload className="h-4 w-4" aria-hidden />
            Issue credentials
          </Button>
        </div>
      </form>
    </Modal>
  );
}

function IssuerDashboard({ issuer, reloadIssuer }: { issuer: IssuerProfile; reloadIssuer: () => void }) {
  const toast = useToast();
  const [filter, setFilter] = useState<"" | "offered" | "active" | "revoked">("");
  const schemas = useLoad(() => api.get<{ schemas: Schema[] }>("/issuer/schemas"), [issuer.id]);
  const credentials = useLoad(
    () =>
      api.get<{ credentials: IssuedCredential[] }>(
        `/issuer/credentials${filter ? `?status=${filter}` : ""}`,
      ),
    [issuer.id, filter],
  );

  const [profileOpen, setProfileOpen] = useState(false);
  const [schemaOpen, setSchemaOpen] = useState(false);
  const [offerOpen, setOfferOpen] = useState(false);
  const [bulkOpen, setBulkOpen] = useState(false);
  const approved = issuer.status === "APPROVED";

  const refresh = () => {
    void schemas.reload(true);
    void credentials.reload(true);
    reloadIssuer();
  };

  const run = async (action: () => Promise<unknown>, message: string) => {
    try {
      await action();
      toast(message);
      refresh();
    } catch (err) {
      toast(errorMessage(err), "error");
    }
  };

  const schemaList = schemas.data?.schemas ?? [];
  const credList = credentials.data?.credentials ?? [];

  return (
    <>
      <PageHeader
        title={issuer.name}
        description={issuer.description || "Manage credential types and issued credentials."}
        action={
          <div className="flex flex-wrap items-center gap-3">
            <Button variant="secondary" onClick={() => setProfileOpen(true)}>
              <Settings className="h-4 w-4" aria-hidden />
              Edit profile
            </Button>
            <Button
              variant="secondary"
              onClick={() => setBulkOpen(true)}
              disabled={!approved || schemaList.length === 0}
            >
              <Upload className="h-4 w-4" aria-hidden />
              Bulk issue (CSV)
            </Button>
            <Button onClick={() => setOfferOpen(true)} disabled={!approved || schemaList.length === 0}>
              <Plus className="h-4 w-4" aria-hidden />
              Issue credential
            </Button>
          </div>
        }
      />

      {!approved && (
        <div className="mb-6">
          <Alert tone={issuer.status === "SUSPENDED" || issuer.status === "REJECTED" ? "error" : "info"}>
            {issuer.status === "SUSPENDED"
              ? "Your college is suspended: issuing is disabled, but you can still cancel invitations."
              : issuer.status === "REJECTED"
                ? "Your application was rejected."
                : "Your college application is awaiting administrator approval. You can issue credentials once it is approved."}
            {issuer.status_reason ? ` Reason: ${issuer.status_reason}` : ""}
          </Alert>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-1">
          <Card className="p-5">
            <h2 className="font-semibold text-slate-900">College email domains</h2>
            <p className="mt-1 text-xs text-slate-500">
              Students can register with a domain only after this domain and the college issuer are approved.
            </p>
            <ul className="mt-3 space-y-3" role="list">
              {issuer.email_domains.length === 0 ? (
                <li className="text-sm text-slate-500">No email domains are registered for this college.</li>
              ) : issuer.email_domains.map((domain) => (
                <li key={domain.id} className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="break-all text-sm font-medium text-slate-900">@{domain.domain}</p>
                    {domain.status_reason && <p className="text-xs text-slate-500">{domain.status_reason}</p>}
                    <p className="text-xs text-slate-400">Submitted {formatDate(domain.created_at)}</p>
                  </div>
                  <Badge tone={domain.status === "APPROVED" ? "green" : domain.status === "REJECTED" ? "red" : "amber"}>{domain.status}</Badge>
                </li>
              ))}
            </ul>
          </Card>

          <Card className="p-5">
            <h2 className="font-semibold text-slate-900">Registry</h2>
            <dl className="mt-3 space-y-2 text-sm">
              <div className="flex justify-between gap-3">
                <dt className="text-slate-500">Awaiting claim</dt>
                <dd className="font-medium text-slate-900">{issuer.stats.offered}</dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-slate-500">Active</dt>
                <dd className="font-medium text-slate-900">{issuer.stats.active}</dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-slate-500">Revoked</dt>
                <dd className="font-medium text-slate-900">{issuer.stats.revoked}</dd>
              </div>
              <div className="gap-1 pt-1">
                <dt className="text-slate-500">Merkle root</dt>
                <dd className="mt-1 break-all font-mono text-xs text-slate-600">{issuer.tree_root}</dd>
              </div>
            </dl>
          </Card>

          <Card className="p-5">
            <div className="flex items-center justify-between">
              <h2 className="font-semibold text-slate-900">Credential types</h2>
              <Button size="sm" variant="secondary" onClick={() => setSchemaOpen(true)} aria-label="New credential type">
                <Plus className="h-3.5 w-3.5" aria-hidden />
              </Button>
            </div>
            {schemas.loading && !schemas.data && <PageLoader label="Loading" />}
            {!schemas.loading && schemaList.length === 0 && (
              <p className="mt-3 text-sm text-slate-500">
                Define what a credential contains (up to 4 fields) before issuing one.
              </p>
            )}
            <ul className="mt-3 space-y-2" role="list">
              {schemaList.map((schema) => (
                <li
                  key={schema.id}
                  className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 p-3"
                >
                  <div className="min-w-0">
                    <p className="truncate font-medium text-slate-900">{schema.name}</p>
                    <p className="truncate text-xs text-slate-500">
                      {schema.fields.map((f) => f.label).join(", ")}
                    </p>
                  </div>
                  <Button
                    variant="ghost"
                    size="sm"
                    aria-label={`Delete ${schema.name}`}
                    onClick={() => {
                      if (!window.confirm(`Delete credential type "${schema.name}"?`)) return;
                      void run(() => api.delete(`/issuer/schemas/${schema.id}`), "Credential type deleted");
                    }}
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden />
                  </Button>
                </li>
              ))}
            </ul>
          </Card>
        </div>

        <div className="lg:col-span-2">
          <Card className="p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="font-semibold text-slate-900">Credentials</h2>
              <select
                aria-label="Filter by status"
                value={filter}
                onChange={(e) => setFilter(e.target.value as typeof filter)}
                className={SELECT_CLASS}
              >
                <option value="">All</option>
                <option value="offered">Awaiting claim</option>
                <option value="active">Active</option>
                <option value="revoked">Revoked</option>
              </select>
            </div>
            {credentials.error && (
              <div className="mt-4">
                <Alert>{credentials.error}</Alert>
              </div>
            )}
            {!credentials.loading && !credentials.error && credList.length === 0 && (
              <div className="mt-4">
                <EmptyState icon={<Plus className="h-6 w-6" />} title="No credentials here yet">
                  Issued credentials appear here. Each starts as an offer with a claim link.
                </EmptyState>
              </div>
            )}
            <ul className="mt-4 grid gap-4 md:grid-cols-2" role="list">
              {credList.map((cred) => (
                <li key={cred.id} className="flex flex-col gap-3 rounded-xl border border-slate-200 p-4">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="truncate font-semibold text-slate-900">{cred.schema.name}</p>
                      <p className="truncate text-sm text-slate-500">{cred.recipient}</p>
                    </div>
                    <StatusBadge status={cred.status} />
                  </div>
                  <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                    {cred.schema.fields.map((field) => (
                      <div key={field.name} className="min-w-0">
                        <dt className="text-xs text-slate-500">{field.label}</dt>
                        <dd className="truncate font-medium text-slate-900">
                          {formatAttr(field, cred.attributes[field.name])}
                        </dd>
                      </div>
                    ))}
                  </dl>
                  <p className="text-xs text-slate-500">
                    {formatExpiry(cred.expires_at)} · Created {formatDate(cred.created_at)}
                    {cred.revocation_reason && ` · Revoked: ${cred.revocation_reason}`}
                  </p>
                  {cred.invitation && <InvitationSummary invitation={cred.invitation} />}
                  <div className="mt-auto flex flex-wrap items-center justify-end gap-2 border-t border-slate-100 pt-3">
                    {cred.status === "offered" && (
                      <>
                        {cred.invitation?.status === "pending" ? (
                          <Button
                            variant="secondary"
                            size="sm"
                            onClick={() => {
                              if (!window.confirm("Cancel this invitation? The emailed link will stop working.")) return;
                              void run(
                                () => api.post(`/issuer/invitations/${cred.invitation?.id}/cancel`),
                                "Invitation cancelled",
                              );
                            }}
                          >
                            Cancel invitation
                          </Button>
                        ) : null}
                        {approved && (
                          <Button
                            variant="secondary"
                            size="sm"
                            onClick={() =>
                              void run(
                                () => api.post(`/issuer/credentials/${cred.id}/invitations`, {}),
                                "New invitation sent",
                              )
                            }
                          >
                            {cred.invitation?.status === "pending" ? "Resend (new link)" : "Send new invitation"}
                          </Button>
                        )}
                        <Button
                          variant="danger"
                          size="sm"
                          onClick={() => {
                            if (!window.confirm("Delete this unclaimed credential?")) return;
                            void run(() => api.delete(`/issuer/credentials/${cred.id}`), "Offer deleted");
                          }}
                        >
                          Delete
                        </Button>
                      </>
                    )}
                    {cred.status === "active" && (
                      <Button
                        variant="danger"
                        size="sm"
                        onClick={() => {
                          const reason = window.prompt("Reason for revoking (optional):");
                          if (reason === null) return;
                          void run(
                            () => api.post(`/issuer/credentials/${cred.id}/revoke`, { reason }),
                            "Credential revoked",
                          );
                        }}
                      >
                        Revoke
                      </Button>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>

      {profileOpen && (
        <EditProfileModal
          issuer={issuer}
          onClose={() => setProfileOpen(false)}
          onSaved={() => {
            setProfileOpen(false);
            refresh();
          }}
        />
      )}
      {schemaOpen && (
        <SchemaModal
          onClose={() => setSchemaOpen(false)}
          onSaved={() => {
            setSchemaOpen(false);
            refresh();
          }}
        />
      )}
      {offerOpen && (
        <OfferModal
          schemas={schemaList}
          onClose={() => setOfferOpen(false)}
          onIssued={(credential) => {
            setOfferOpen(false);
            if (credential.invitation?.delivery_status === "failed") {
              toast("Credential created, but the invitation email could not be sent. Use \"Send new invitation\" to retry.", "error");
            } else {
              toast(`Invitation sent to ${credential.invitation?.invited_email ?? "the student"}`);
            }
            refresh();
          }}
        />
      )}
      {bulkOpen && (
        <BulkModal
          schemas={schemaList}
          onClose={() => setBulkOpen(false)}
          onDone={refresh}
        />
      )}
    </>
  );
}

export function IssuerPage() {
  const { data, error, loading, reload } = useLoad(() =>
    api.get<{ issuer: IssuerProfile | null }>("/issuer"),
  );

  if (loading && !data) return <PageLoader label="Loading issuer" />;
  if (error) return <Alert>{error}</Alert>;
  if (!data?.issuer) return <Alert>No college profile is linked to this account.</Alert>;
  return <IssuerDashboard issuer={data.issuer} reloadIssuer={() => void reload(true)} />;
}
