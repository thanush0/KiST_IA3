import { Plus, QrCode, Trash2 } from "lucide-react";
import { useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  Alert,
  Badge,
  Button,
  Card,
  CopyButton,
  EmptyState,
  Input,
  Modal,
  PageHeader,
  PageLoader,
  Select,
  Textarea,
  useLoad,
  useToast,
} from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { formatDate, verifyLink } from "../lib/format";
import type {
  AttrValue,
  FieldType,
  MerchantProfile,
  Predicate,
  Schema,
  VerificationRequest,
} from "../lib/types";

type Op = Predicate["op"];

/** Mirrors OPS_BY_TYPE in backend/app/encoding.py. */
const OPERATORS: Record<FieldType, Op[]> = {
  number: ["eq", "gte", "lte", "between"],
  date: ["gte", "lte", "between", "age_gte"],
  boolean: ["eq"],
  string: ["eq"],
};

const OP_LABELS: Record<Op, string> = {
  eq: "equals",
  gte: "at least / on or after",
  lte: "at most / on or before",
  between: "between",
  age_gte: "age at least (years)",
};

interface DraftPredicate {
  field: string;
  op: Op;
  value: string;
  value2: string;
  flag: boolean;
}

const emptyPredicate = (): DraftPredicate => ({
  field: "",
  op: "eq",
  value: "",
  value2: "",
  flag: true,
});

function toValue(type: FieldType, raw: string, flag: boolean): AttrValue {
  if (type === "boolean") return flag;
  if (type === "number") return Number(raw);
  return raw;
}

function toPredicate(schema: Schema, draft: DraftPredicate): Predicate {
  const field = schema.fields.find((f) => f.name === draft.field);
  if (!field) throw new Error("Choose a field for every condition.");
  if (draft.op === "age_gte") {
    const years = Number(draft.value);
    if (!Number.isInteger(years) || years < 1 || years > 150) {
      throw new Error("Minimum age must be a whole number between 1 and 150.");
    }
    return { field: field.name, op: "age_gte", value: years };
  }
  const predicate: Predicate = {
    field: field.name,
    op: draft.op,
    value: toValue(field.type, draft.value, draft.flag),
  };
  if (draft.op === "between") predicate.value2 = toValue(field.type, draft.value2, false);
  return predicate;
}

function inputType(type: FieldType): string {
  return type === "date" ? "date" : type === "number" ? "number" : "text";
}

const CONTROL =
  "rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-600/20";

export function VerifierPage() {
  const toast = useToast();
  const { data, error, loading, reload } = useLoad(() =>
    api.get<{ requests: VerificationRequest[] }>("/verifier/requests"),
  );
  const me = useLoad(() => api.get<{ merchant: MerchantProfile }>("/merchants/me"));
  const approved = me.data?.merchant.status === "APPROVED";
  const { data: schemaData } = useLoad(() => api.get<{ schemas: Schema[] }>("/schemas"));
  const schemas = schemaData?.schemas ?? [];

  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [schemaId, setSchemaId] = useState("");
  const [drafts, setDrafts] = useState<DraftPredicate[]>([]);
  const [singleUse, setSingleUse] = useState(false);

  const schema = schemas.find((s) => s.id === schemaId);

  const openForm = () => {
    setName("");
    setDescription("");
    setSchemaId(schemas[0]?.id ?? "");
    setDrafts([]);
    setSingleUse(false);
    setFormError(null);
    setOpen(true);
  };

  const patchDraft = (index: number, patch: Partial<DraftPredicate>) =>
    setDrafts((list) => list.map((d, i) => (i === index ? { ...d, ...patch } : d)));

  const chooseField = (index: number, fieldName: string) => {
    const type = schema?.fields.find((f) => f.name === fieldName)?.type;
    patchDraft(index, {
      ...emptyPredicate(),
      field: fieldName,
      op: type ? OPERATORS[type][0] : "eq",
    });
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!schema) return;
    setFormError(null);
    setBusy(true);
    try {
      const predicates = drafts.map((d) => toPredicate(schema, d));
      await api.post("/verifier/requests", {
        name,
        description,
        schema_id: schema.id,
        predicates,
        single_use: singleUse,
      });
      toast("Verification request created");
      setOpen(false);
      void reload(true);
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const toggleActive = async (req: VerificationRequest) => {
    try {
      await api.patch(`/verifier/requests/${req.id}`, { active: !req.active });
      toast(req.active ? "Request closed" : "Request reopened");
      void reload(true);
    } catch (err) {
      toast(errorMessage(err), "error");
    }
  };

  const remove = async (req: VerificationRequest) => {
    if (!window.confirm(`Delete "${req.name}" and all of its presentations?`)) return;
    try {
      await api.delete(`/verifier/requests/${req.id}`);
      toast("Request deleted");
      void reload(true);
    } catch (err) {
      toast(errorMessage(err), "error");
    }
  };

  if (loading && !data) return <PageLoader label="Loading requests" />;
  if (error) return <Alert>{error}</Alert>;

  const requests = data?.requests ?? [];

  return (
    <>
      <PageHeader
        title="Verify credentials"
        description="Create verification requests and share them as links."
        action={
          <Button onClick={openForm} disabled={schemas.length === 0 || !approved}>
            <Plus className="h-4 w-4" aria-hidden />
            New request
          </Button>
        }
      />

      {me.data && !approved && (
        <div className="mb-5">
          <Alert tone="info">
            Rules can be created only after an administrator approves your business.{" "}
            <Link to="/app/merchant" className="font-medium underline">View status</Link>
          </Alert>
        </div>
      )}

      {schemas.length === 0 && (
        <div className="mb-5">
          <Alert tone="info">
            No credential types exist yet. An issuer has to define one before you can request
            proofs against it.
          </Alert>
        </div>
      )}

      {requests.length === 0 ? (
        <EmptyState
          icon={<QrCode className="h-6 w-6" />}
          title="No verification requests yet"
          action={
            <Button onClick={openForm} disabled={schemas.length === 0 || !approved}>
              Create one
            </Button>
          }
        >
          Define what you want to be proven and share the link. Holders answer with a
          zero-knowledge proof.
        </EmptyState>
      ) : (
        <div className="space-y-4">
          {requests.map((req) => (
            <Card key={req.id} className={req.active ? undefined : "opacity-70"}>
              <div className="flex flex-wrap items-start justify-between gap-4 p-5">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="font-semibold text-slate-900">{req.name}</h3>
                    <Badge tone={req.active ? "green" : "slate"}>
                      {req.active ? "Open" : "Closed"}
                    </Badge>
                    <Badge tone="brand">{req.presentation_count ?? 0} verified</Badge>
                    {req.single_use && <Badge tone="amber">One per credential</Badge>}
                  </div>
                  {req.description && (
                    <p className="mt-1 text-sm text-slate-600">{req.description}</p>
                  )}
                  <p className="mt-1 text-sm text-slate-500">
                    {req.schema.name} · {req.schema.issuer?.name ?? "Unknown issuer"} · created{" "}
                    {formatDate(req.created_at)}
                  </p>
                  {req.conditions.length > 0 && (
                    <ul className="mt-3 flex flex-wrap gap-2" role="list">
                      {req.conditions.map((c) => (
                        <li key={c}>
                          <Badge>{c}</Badge>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
                <div className="flex shrink-0 flex-wrap items-center gap-2">
                  <Link
                    to={`/app/verifier/${req.id}`}
                    className="text-sm font-medium text-brand-700 hover:text-brand-800"
                  >
                    Details
                  </Link>
                  <Button variant="secondary" size="sm" onClick={() => void toggleActive(req)}>
                    {req.active ? "Close" : "Reopen"}
                  </Button>
                  <Button
                    variant="danger"
                    size="sm"
                    onClick={() => void remove(req)}
                    aria-label={`Delete ${req.name}`}
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden />
                  </Button>
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-3 border-t border-slate-100 bg-slate-50/60 px-5 py-3">
                <CopyButton value={verifyLink(req.id)} label="Copy link" />
                <a
                  href={`/verify/${req.id}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-sm font-medium text-brand-700 hover:text-brand-800"
                >
                  Open as holder
                </a>
              </div>
            </Card>
          ))}
        </div>
      )}

      <Modal open={open} title="New verification request" onClose={() => setOpen(false)} wide>
        <form onSubmit={submit} className="space-y-5">
          {formError && <Alert>{formError}</Alert>}
          <Input
            label="Request name"
            required
            minLength={2}
            maxLength={100}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          <Textarea
            label="Description (shown to holders)"
            maxLength={500}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="What this check is for"
          />
          <Select
            label="Credential type"
            required
            value={schemaId}
            onChange={(e) => {
              setSchemaId(e.target.value);
              setDrafts([]);
            }}
          >
            {schemas.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name} - {s.issuer?.name ?? "unknown issuer"}
              </option>
            ))}
          </Select>

          {schema && (
            <fieldset className="space-y-3">
              <legend className="text-sm font-medium text-slate-700">
                Conditions to prove (optional)
              </legend>
              {drafts.length === 0 && (
                <p className="text-sm text-slate-500">
                  With no conditions, any valid, unrevoked, unexpired credential of this type
                  passes.
                </p>
              )}
              {drafts.map((draft, i) => {
                const field = schema.fields.find((f) => f.name === draft.field);
                return (
                  <div
                    key={i}
                    className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 p-3"
                  >
                    <select
                      aria-label="Field"
                      value={draft.field}
                      onChange={(e) => chooseField(i, e.target.value)}
                      className={CONTROL}
                      required
                    >
                      <option value="">Field…</option>
                      {schema.fields
                        .filter((f) => f.name === draft.field || !drafts.some((d) => d.field === f.name))
                        .map((f) => (
                          <option key={f.name} value={f.name}>
                            {f.label}
                          </option>
                        ))}
                    </select>
                    {field && (
                      <select
                        aria-label="Condition"
                        value={draft.op}
                        onChange={(e) => patchDraft(i, { op: e.target.value as Op })}
                        className={CONTROL}
                      >
                        {OPERATORS[field.type].map((op) => (
                          <option key={op} value={op}>
                            {OP_LABELS[op]}
                          </option>
                        ))}
                      </select>
                    )}
                    {field && field.type === "boolean" && (
                      <select
                        aria-label="Value"
                        value={draft.flag ? "true" : "false"}
                        onChange={(e) => patchDraft(i, { flag: e.target.value === "true" })}
                        className={CONTROL}
                      >
                        <option value="true">true</option>
                        <option value="false">false</option>
                      </select>
                    )}
                    {field && field.type !== "boolean" && (
                      <>
                        <input
                          aria-label={draft.op === "between" ? "Lower bound" : "Value"}
                          type={draft.op === "age_gte" ? "number" : inputType(field.type)}
                          value={draft.value}
                          onChange={(e) => patchDraft(i, { value: e.target.value })}
                          className={`${CONTROL} min-w-0 flex-1`}
                          maxLength={64}
                          required
                        />
                        {draft.op === "between" && (
                          <input
                            aria-label="Upper bound"
                            type={inputType(field.type)}
                            value={draft.value2}
                            onChange={(e) => patchDraft(i, { value2: e.target.value })}
                            className={`${CONTROL} min-w-0 flex-1`}
                            maxLength={64}
                            required
                          />
                        )}
                      </>
                    )}
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label="Remove condition"
                      onClick={() => setDrafts((list) => list.filter((_, n) => n !== i))}
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden />
                    </Button>
                  </div>
                );
              })}
              {drafts.length < Math.min(4, schema.fields.length) && (
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => setDrafts((list) => [...list, emptyPredicate()])}
                >
                  <Plus className="h-3.5 w-3.5" aria-hidden /> Add condition
                </Button>
              )}
            </fieldset>
          )}

          <label className="flex items-start gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              className="mt-0.5"
              checked={singleUse}
              onChange={(e) => setSingleUse(e.target.checked)}
            />
            <span>
              Accept each credential only once for this request. The verifier sees an opaque
              per-credential tag, never the credential itself.
            </span>
          </label>

          <div className="flex justify-end gap-3 pt-1">
            <Button variant="secondary" onClick={() => setOpen(false)} disabled={busy}>
              Cancel
            </Button>
            <Button type="submit" loading={busy} disabled={!schema}>
              Create request
            </Button>
          </div>
        </form>
      </Modal>
    </>
  );
}
