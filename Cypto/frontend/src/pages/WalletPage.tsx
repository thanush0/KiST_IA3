import { Building2, Download, Wallet } from "lucide-react";
import { useState } from "react";
import type { FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { UnlockWallet } from "../components/Layout";
import {
  Alert,
  Button,
  Card,
  EmptyState,
  Input,
  PageHeader,
  PageLoader,
  StatusBadge,
  useLoad,
} from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { extractToken, stashToken } from "../lib/claim";
import { formatAttr, formatDate, formatExpiry } from "../lib/format";
import type { AttrValue, SchemaField, WalletCredential } from "../lib/types";

export function AttributeList({
  fields,
  attributes,
}: {
  fields: SchemaField[];
  attributes: Record<string, AttrValue>;
}) {
  return (
    <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
      {fields.map((field) => (
        <div key={field.name} className="min-w-0">
          <dt className="text-xs text-slate-500">{field.label}</dt>
          <dd className="truncate font-medium text-slate-900">
            {formatAttr(field, attributes[field.name])}
          </dd>
        </div>
      ))}
    </dl>
  );
}

export function CredentialCard({ credential }: { credential: WalletCredential }) {
  const revoked = credential.status === "revoked";
  return (
    <Card className={revoked ? "opacity-75" : undefined}>
      <div className="flex items-start justify-between gap-3 border-b border-slate-100 p-5">
        <div className="min-w-0">
          <h3 className="truncate font-semibold text-slate-900">{credential.schema.name}</h3>
          <p className="mt-0.5 flex items-center gap-1.5 truncate text-sm text-slate-500">
            <Building2 className="h-3.5 w-3.5 shrink-0" aria-hidden />
            {credential.issuer.name}
          </p>
        </div>
        <StatusBadge status={credential.status} />
      </div>
      <div className="p-5">
        <AttributeList fields={credential.schema.fields} attributes={credential.attributes} />
        <p className="mt-4 border-t border-slate-100 pt-3 text-xs text-slate-500">
          {revoked
            ? `Revoked ${formatDate(credential.revoked_at)}${
                credential.revocation_reason ? ` - ${credential.revocation_reason}` : ""
              }`
            : `${formatExpiry(credential.expires_at)} · Added ${formatDate(credential.claimed_at)}`}
        </p>
      </div>
    </Card>
  );
}

export function WalletPage() {
  const { secret } = useAuth();
  const navigate = useNavigate();
  const [input, setInput] = useState("");
  const [inputError, setInputError] = useState<string | null>(null);
  const { data, error, loading } = useLoad(() =>
    api.get<{ credentials: WalletCredential[] }>("/wallet/credentials"),
  );

  if (!secret) {
    return (
      <>
        <PageHeader title="Wallet" />
        <UnlockWallet />
      </>
    );
  }

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const token = extractToken(input);
    if (!token) {
      setInputError("That does not look like a claim link from your college's email.");
      return;
    }
    setInputError(null);
    stashToken(token);
    navigate("/claim");
  };

  const credentials = data?.credentials ?? [];

  return (
    <>
      <PageHeader
        title="Wallet"
        description="Your credentials. Attribute values shown here are visible only to you."
      />

      <Card className="mb-6 p-5">
        <form onSubmit={submit} className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <div className="flex-1">
            <Input
              label="Claim a credential"
              placeholder="Paste the claim link from your invitation email"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              autoComplete="off"
            />
          </div>
          <Button type="submit" disabled={!input.trim()}>
            <Download className="h-4 w-4" aria-hidden />
            Claim
          </Button>
        </form>
        {inputError && <p className="mt-2 text-sm text-red-700">{inputError}</p>}
      </Card>

      {loading && !data && <PageLoader label="Loading wallet" />}
      {error && <Alert>{error}</Alert>}
      {!loading && !error && credentials.length === 0 && (
        <EmptyState icon={<Wallet className="h-6 w-6" />} title="Your wallet is empty">
          When your college emails you a claim link, open it or paste it above to add the
          credential here.
        </EmptyState>
      )}
      <div className="grid gap-5 md:grid-cols-2">
        {credentials.map((credential) => (
          <CredentialCard key={credential.id} credential={credential} />
        ))}
      </div>
    </>
  );
}
