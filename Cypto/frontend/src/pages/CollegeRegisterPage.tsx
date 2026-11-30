import { useState } from "react";
import type { FormEvent } from "react";
import { Link, Navigate } from "react-router-dom";
import { PublicLayout } from "../components/Layout";
import { Alert, Button, Card, Input, PageLoader, Select } from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { useAuth } from "../lib/auth";

const TYPES = ["University", "Deemed University", "Autonomous College", "Affiliated College", "Polytechnic", "Institute", "Other"];

export function CollegeRegisterPage() {
  const { user, loading } = useAuth();
  const [form, setForm] = useState({ college_name: "", email: "", website: "https://", address: "", college_type: "Affiliated College", affiliation: "", accreditation: "", admin_name: "", admin_designation: "", contact_number: "", password: "" });
  const [documents, setDocuments] = useState<File[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (loading) return <PageLoader />;
  if (user) return <Navigate to="/app" replace />;
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm(f => ({ ...f, [key]: e.target.value }));
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setError(null); setBusy(true);
    try {
      const data = new FormData();
      Object.entries(form).forEach(([key, value]) => data.append(key, value));
      documents.forEach(file => data.append("documents", file));
      await api.upload("/colleges/register", data);
      window.location.assign("/app/issuer");
    } catch (err) { setError(errorMessage(err)); setBusy(false); }
  };
  return <PublicLayout><Card className="mx-auto max-w-2xl p-6 sm:p-8">
    <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Register your college</h1>
    <p className="mt-2 text-sm text-slate-600">Submit your institution details and supporting documents. An administrator must approve your application before you can issue credentials.</p>
    <form onSubmit={submit} className="mt-6 grid gap-4 sm:grid-cols-2">
      {error && <div className="sm:col-span-2"><Alert>{error}</Alert></div>}
      <Input label="College / institution name" required minLength={2} maxLength={100} value={form.college_name} onChange={set("college_name")} />
      <Select label="Institution type" value={form.college_type} onChange={e => setForm(f => ({...f, college_type:e.target.value}))}>{TYPES.map(t => <option key={t}>{t}</option>)}</Select>
      <Input label="Official email" type="email" required value={form.email} onChange={set("email")} />
      <Input label="Official website" type="url" required value={form.website} onChange={set("website")} />
      <div className="sm:col-span-2"><Input label="Registered address" required minLength={5} value={form.address} onChange={set("address")} /></div>
      <Input label="Affiliation / university" required value={form.affiliation} onChange={set("affiliation")} />
      <Input label="Accreditation (optional)" value={form.accreditation} onChange={set("accreditation")} />
      <Input label="Contact person name" required value={form.admin_name} onChange={set("admin_name")} />
      <Input label="Contact person's designation" required value={form.admin_designation} onChange={set("admin_designation")} />
      <Input label="Contact number" required value={form.contact_number} onChange={set("contact_number")} />
      <Input label="Password" type="password" required minLength={10} maxLength={128} value={form.password} onChange={set("password")} hint="At least 10 characters." />
      <div className="sm:col-span-2"><label className="block text-sm font-medium text-slate-700">Supporting documents (PDF, PNG or JPEG; up to 5 files, 5 MB each)</label><input className="mt-2 block w-full text-sm" type="file" accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg" multiple required onChange={e => setDocuments(Array.from(e.target.files ?? []).slice(0,5))} /></div>
      <div className="sm:col-span-2"><Button type="submit" loading={busy} className="w-full">Submit college application</Button></div>
    </form>
    <p className="mt-5 text-center text-sm text-slate-500">Already registered? <Link to="/login" className="font-medium text-brand-700">Sign in</Link></p>
  </Card></PublicLayout>;
}
