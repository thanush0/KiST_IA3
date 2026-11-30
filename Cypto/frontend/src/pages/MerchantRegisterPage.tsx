import { useState } from "react";
import type { FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { PublicLayout } from "../components/Layout";
import { Alert, Button, Card, Input, PageLoader, Select, Textarea, useLoad } from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { useAuth } from "../lib/auth";

/** Business registration. The account is created, but it is not trusted until an
 *  administrator approves it. */
export function MerchantRegisterPage() {
  const { user, loading, registerMerchant } = useAuth();
  const navigate = useNavigate();
  const cats = useLoad(() => api.get<{ categories: string[] }>("/merchants/categories"));
  const [form, setForm] = useState({
    business_name: "",
    description: "",
    website: "https://",
    category: "Retail",
    owner_name: "",
    email: "",
    password: "",
  });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (loading) return <PageLoader />;
  if (user && !busy) return <Navigate to="/app/merchant" replace />;

  const set = (key: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await registerMerchant(form);
      navigate("/app/merchant", { replace: true });
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };

  return (
    <PublicLayout>
      <Card className="mx-auto max-w-lg p-6 sm:p-8">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Register your business
        </h1>
        <p className="mt-1.5 text-sm text-slate-500">
          An administrator reviews every business before it can create verification requests.
          Registering does not make you a trusted merchant.
        </p>
        <form onSubmit={submit} className="mt-6 space-y-4">
          {error && <Alert>{error}</Alert>}
          <Input label="Business name" required minLength={2} maxLength={100}
            value={form.business_name} onChange={set("business_name")} />
          <Textarea label="Description" maxLength={500} value={form.description}
            onChange={set("description")} placeholder="What you sell" />
          <Input label="Website" type="url" required maxLength={200} value={form.website}
            onChange={set("website")} />
          <Select label="Category" value={form.category} onChange={set("category")}>
            {(cats.data?.categories ?? ["Retail"]).map((c) => (
              <option key={c}>{c}</option>
            ))}
          </Select>
          <Input label="Your name" autoComplete="name" required minLength={2} maxLength={100}
            value={form.owner_name} onChange={set("owner_name")} />
          <Input label="Email" type="email" autoComplete="email" required maxLength={254}
            value={form.email} onChange={set("email")}
            hint="Used to sign in and as the business contact." />
          <Input label="Password" type="password" autoComplete="new-password" required
            minLength={10} maxLength={128} value={form.password} onChange={set("password")}
            hint="At least 10 characters." />
          <Button type="submit" loading={busy} className="w-full">
            Submit for review
          </Button>
        </form>
        <p className="mt-6 text-center text-sm text-slate-500">
          Not a business?{" "}
          <Link to="/register" className="font-medium text-brand-700 hover:text-brand-800">
            Create a student account
          </Link>
          <span className="mx-2">·</span>
          <Link to="/register/college" className="font-medium text-brand-700 hover:text-brand-800">
            Register a college
          </Link>
        </p>
      </Card>
    </PublicLayout>
  );
}
