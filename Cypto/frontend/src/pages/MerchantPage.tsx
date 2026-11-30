import { ExternalLink, Store } from "lucide-react";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  Alert, Badge, Button, Card, Input, PageHeader, PageLoader, Select, Textarea, useLoad, useToast,
} from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { formatDate } from "../lib/format";
import type { MerchantProfile, MerchantStatus, VerificationRequest } from "../lib/types";

const STATUS: Record<MerchantStatus, { tone: "green" | "amber" | "red" | "slate"; text: string }> = {
  APPROVED: { tone: "green", text: "Approved" },
  PENDING_VERIFICATION: { tone: "amber", text: "Awaiting review" },
  UNDER_REVIEW: { tone: "amber", text: "Under review" },
  REJECTED: { tone: "red", text: "Rejected" },
  SUSPENDED: { tone: "red", text: "Suspended" },
};

export function statusMessage(status: MerchantStatus): string | null {
  switch (status) {
    case "APPROVED":
      return null;
    case "REJECTED":
      return "Your application was rejected. You cannot create verification requests.";
    case "SUSPENDED":
      return "Your account is suspended. New requests are blocked and students cannot answer open ones.";
    default:
      return "An administrator has not approved your business yet. Until then you cannot create verification rules or requests.";
  }
}

export function MerchantStatusBadge({ status }: { status: MerchantStatus }) {
  const s = STATUS[status];
  return <Badge tone={s.tone}>{s.text}</Badge>;
}

export function MerchantPage() {
  const toast = useToast();
  const me = useLoad(() => api.get<{ merchant: MerchantProfile }>("/merchants/me"));
  const rules = useLoad(() => api.get<{ requests: VerificationRequest[] }>("/verifier/requests"));
  const cats = useLoad(() => api.get<{ categories: string[] }>("/merchants/categories"));
  const [draft, setDraft] = useState({ description: "", website: "", category: "Retail" });
  const [shop, setShop] = useState({ rule: "", percent: 10 });
  const [busy, setBusy] = useState<"profile" | "shop" | null>(null);
  const [error, setError] = useState<string | null>(null);

  const profile = me.data?.merchant;
  useEffect(() => {
    if (!profile) return;
    setDraft({ description: profile.description, website: profile.website, category: profile.category });
    setShop({ rule: profile.shop_rule_id ?? "", percent: profile.student_discount_percent });
  }, [profile]);

  if (me.loading) return <PageLoader />;
  if (me.error || !profile) return <Alert>{me.error ?? "Could not load your profile."}</Alert>;

  const save = async (which: "profile" | "shop", body: Record<string, unknown>) => {
    setBusy(which);
    setError(null);
    try {
      const res = await api.patch<{ merchant: MerchantProfile }>("/merchants/me", body);
      me.setData(res);
      toast("Saved");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const onProfile = (e: FormEvent) => {
    e.preventDefault();
    void save("profile", draft);
  };
  const onShop = (e: FormEvent) => {
    e.preventDefault();
    void save("shop", { shop_rule_id: shop.rule || null, student_discount_percent: shop.percent });
  };
  const note = statusMessage(profile.status);
  const approved = profile.status === "APPROVED";

  return (
    <>
      <PageHeader
        title={profile.business_name}
        description={`Registered ${formatDate(profile.created_at)}`}
        action={<MerchantStatusBadge status={profile.status} />}
      />
      {note && (
        <div className="mb-5">
          <Alert tone={profile.status === "PENDING_VERIFICATION" ? "info" : "error"}>
            {note}
            {profile.status_reason && <> Reason: {profile.status_reason}</>}
          </Alert>
        </div>
      )}
      {error && (
        <div className="mb-5">
          <Alert>{error}</Alert>
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-2">
        <Card className="p-5">
          <h2 className="font-semibold text-slate-900">Business profile</h2>
          <form onSubmit={onProfile} className="mt-4 space-y-4">
            <Input label="Business name" value={profile.business_name} disabled
              hint="Fixed after review. Contact support to change it." />
            <Input label="Sign-in email" value={profile.owner.email} disabled />
            <Textarea label="Description" maxLength={500} value={draft.description}
              onChange={(e) => setDraft({ ...draft, description: e.target.value })} />
            <Input label="Website" type="url" maxLength={200} value={draft.website}
              onChange={(e) => setDraft({ ...draft, website: e.target.value })} />
            <Select label="Category" value={draft.category}
              onChange={(e) => setDraft({ ...draft, category: e.target.value })}>
              {(cats.data?.categories ?? [draft.category]).map((c) => (
                <option key={c}>{c}</option>
              ))}
            </Select>
            <Button type="submit" loading={busy === "profile"}>Save profile</Button>
          </form>
        </Card>

        <Card className="p-5">
          <h2 className="flex items-center gap-2 font-semibold text-slate-900">
            <Store className="h-4 w-4" aria-hidden /> Demonstration shop
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            A simulated storefront with sample products shows students how the flow works. It is a
            demo only; a real shop creates checks from its own server through the verifier API.
          </p>
          <form onSubmit={onShop} className="mt-4 space-y-4">
            <Select label="Eligibility rule for the discount" value={shop.rule}
              onChange={(e) => setShop({ ...shop, rule: e.target.value })}>
              <option value="">No discount</option>
              {(rules.data?.requests ?? []).filter((r) => r.active).map((r) => (
                <option key={r.id} value={r.id}>{r.name}</option>
              ))}
            </Select>
            <Input label="Discount (%)" type="number" min={1} max={90} value={shop.percent}
              onChange={(e) => setShop({ ...shop, percent: Number(e.target.value) })} />
            <div className="flex flex-wrap items-center gap-3">
              <Button type="submit" loading={busy === "shop"}>Save shop settings</Button>
              {approved && (
                <Link to={`/shop/${profile.id}`} target="_blank"
                  className="inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:text-brand-800">
                  Open demo shop <ExternalLink className="h-3.5 w-3.5" aria-hidden />
                </Link>
              )}
            </div>
          </form>
        </Card>
      </div>
    </>
  );
}
