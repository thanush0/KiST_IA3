import { ArrowRight, Building2, ScanLine, ShieldCheck, Wallet } from "lucide-react";
import { Link } from "react-router-dom";
import { Alert, Card, PageHeader, PageLoader, useLoad } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { DashboardStats, Role } from "../lib/types";

interface AdminOverviewStats {
  colleges: { total: number; pending: number; approved: number; rejected: number; suspended: number };
  credentials_issued: number;
  students: number;
  merchants: number;
  merchants_pending: number;
  verification_requests: number;
}

export function Dashboard() {
  const { user } = useAuth();
  const { data, error, loading } = useLoad(() => api.get<DashboardStats>("/dashboard"));
  const adminStats = useLoad(
    () => user?.role === "admin" ? api.get<AdminOverviewStats>("/admin/stats") : Promise.resolve(null),
    [user?.id, user?.role],
  );

  if (loading) return <PageLoader />;
  if (error || !data) return <Alert>{error ?? "Could not load your overview."}</Alert>;

  const cards: { roles: Role[]; to: string; icon: typeof Wallet; title: string; stat: number; unit: string; text: string; cta: string }[] = [
    {
      roles: ["student"],
      to: "/app/wallet",
      icon: Wallet,
      title: "Wallet",
      stat: data.wallet_credentials,
      unit: data.wallet_credentials === 1 ? "active credential" : "active credentials",
      text: "Claim credentials and use them to answer verification requests.",
      cta: "Open wallet",
    },
    {
      roles: ["college"],
      to: "/app/issuer",
      icon: Building2,
      title: "Issue",
      stat: data.issued_credentials,
      unit: data.pending_offers
        ? `issued · ${data.pending_offers} awaiting claim`
        : "credentials issued",
      text: data.is_issuer
        ? "Issue new credentials, track claims and revoke when needed."
        : "Your college profile is not available yet.",
      cta: "Manage credentials",
    },
    {
      roles: ["merchant"],
      to: "/app/checks",
      icon: ScanLine,
      title: "Verify",
      stat: data.verified_presentations,
      unit: `verified across ${data.verification_requests} request${data.verification_requests === 1 ? "" : "s"}`,
      text: "Create eligibility checks for your customers and read the yes or no result.",
      cta: "Eligibility checks",
    },
  ];

  const visible = cards.filter((card) => user && card.roles.includes(user.role));
  if (user?.role === "admin") {
    if (adminStats.loading && !adminStats.data) return <PageLoader />;
    if (adminStats.error || !adminStats.data) {
      return <Alert>{adminStats.error ?? "Could not load platform statistics."}</Alert>;
    }
    const adminCards = [
      ["Students", adminStats.data.students],
      ["Colleges", adminStats.data.colleges.total],
      ["Colleges awaiting review", adminStats.data.colleges.pending],
      ["Merchants awaiting review", adminStats.data.merchants_pending],
      ["Credentials issued", adminStats.data.credentials_issued],
      ["Verification rules", adminStats.data.verification_requests],
    ] as const;
    return (
      <>
        <PageHeader title="Platform overview" description="Review platform activity and manage college, domain, merchant and account approvals." />
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {adminCards.map(([label, value]) => <Card key={label} className="p-5">
            <p className="text-sm text-slate-500">{label}</p>
            <p className="mt-2 text-2xl font-semibold tabular-nums text-slate-900">{value}</p>
          </Card>)}
        </div>
        <Card className="mt-5 flex flex-wrap items-center justify-between gap-4 p-5">
          <div className="flex items-center gap-3">
            <span className="grid h-10 w-10 place-items-center rounded-lg bg-brand-50 text-brand-700"><ShieldCheck className="h-5 w-5" aria-hidden /></span>
            <div><h2 className="font-semibold text-slate-900">Administration</h2><p className="text-sm text-slate-500">Review requests, manage accounts and inspect the audit log.</p></div>
          </div>
          <Link to="/app/admin" className="inline-flex items-center gap-1.5 text-sm font-medium text-brand-700 hover:text-brand-800">Open administration <ArrowRight className="h-4 w-4" aria-hidden /></Link>
        </Card>
      </>
    );
  }

  const guide: Partial<Record<Role, string>> = {
    student: "Claim the credential your college issued to your email, then use it to answer a merchant's verification request. Your wallet never shares the credential itself.",
    college: "Colleges can issue credentials once an administrator approves the application. Create a credential type, issue to a student, and the student claims it from their wallet.",
    merchant: "Register your business and wait for approval. Then define a rule, create a check for a customer, and receive only Eligible or Not eligible. A real store creates checks from its own server through the verifier API.",
    admin: "Review college applications and email domains, approve or reject merchants, manage account access, and inspect the audit log.",
  };

  return (
    <>
      <PageHeader
        title={`Hello, ${user?.name.split(" ")[0] ?? "there"}`}
        description="Issue, hold and verify privacy-preserving credentials."
      />
      <div className="grid gap-5 md:grid-cols-3">
        {visible.map(({ to, icon: Icon, title, stat, unit, text, cta }) => (
          <Card key={to} className="flex flex-col p-5">
            <div className="flex items-center gap-3">
              <span className="grid h-10 w-10 place-items-center rounded-lg bg-brand-50 text-brand-700">
                <Icon className="h-5 w-5" aria-hidden />
              </span>
              <h2 className="font-semibold text-slate-900">{title}</h2>
            </div>
            <p className="mt-5 text-3xl font-semibold tabular-nums text-slate-900">{stat}</p>
            <p className="text-sm text-slate-500">{unit}</p>
            <p className="mt-4 flex-1 text-sm text-slate-600">{text}</p>
            <Link
              to={to}
              className="mt-5 inline-flex items-center gap-1.5 text-sm font-medium text-brand-700 hover:text-brand-800"
            >
              {cta} <ArrowRight className="h-4 w-4" aria-hidden />
            </Link>
          </Card>
        ))}
      </div>

      {user && guide[user.role] && (
        <Card className="mt-6 p-5">
          <h2 className="font-semibold text-slate-900">How it works</h2>
          <p className="mt-2 text-sm text-slate-600">{guide[user.role]}</p>
        </Card>
      )}
    </>
  );
}
