import { ArrowRight, Building2, Check, EyeOff, Fingerprint, KeyRound, Lock, RefreshCcw, ScanLine, ShieldCheck, Wallet, X } from "lucide-react";
import { Link } from "react-router-dom";
import { Logo } from "../components/ui";
import { useAuth } from "../lib/auth";

const ROLES = [
  {
    icon: Building2,
    title: "Issue",
    text: "Organisations define credential types and issue signed credentials - a student ID, a membership, a proof of age.",
  },
  {
    icon: Wallet,
    title: "Hold",
    text: "People keep credentials in a wallet bound to a secret key that is generated in their browser and never shared.",
  },
  {
    icon: ScanLine,
    title: "Verify",
    text: "Verifiers ask a question - \"over 18?\" - and get a cryptographic yes, with no personal data attached.",
  },
];

const STEPS = [
  ["An issuer signs your credential", "Your attributes are hashed and signed with the issuer's EdDSA key, then added to the issuer's public registry."],
  ["A verifier shares a request", "A link or QR code states exactly what must be proven, such as \"age is at least 18\"."],
  ["Your browser builds a proof", "A zk-SNARK is generated on your device. It proves the statement about a validly signed, unrevoked credential."],
  ["The verifier gets a yes", "The proof is checked in milliseconds. The verifier learns that the condition holds - nothing else."],
];

const FEATURES = [
  { icon: EyeOff, title: "Selective disclosure", text: "Prove a range, an equality or a minimum age without revealing the underlying value." },
  { icon: Fingerprint, title: "Holder binding", text: "Credentials are tied to your wallet key. A copied credential is useless to anyone else." },
  { icon: RefreshCcw, title: "Private revocation", text: "Issuers can revoke instantly. Proofs show a credential is still valid without identifying it." },
  { icon: Lock, title: "Replay protection", text: "Each proof is bound to a one-time challenge and cannot be reused or forwarded." },
  { icon: KeyRound, title: "One-time requests", text: "Optional nullifiers stop the same credential being presented twice - still anonymously." },
  { icon: ShieldCheck, title: "Groth16 proofs", text: "Compact proofs over BN254, generated with circom and snarkjs, verified server-side." },
];

export function Landing() {
  const { user } = useAuth();
  const cta = user ? "/app" : "/register";

  return (
    <div className="bg-white">
      <div className="bg-ink text-white">
        <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-5 sm:px-6">
          <Logo light />
          <nav className="flex items-center gap-2 sm:gap-4">
            <Link
              to="/receipt"
              className="hidden rounded-lg px-3 py-2 text-sm text-slate-300 hover:text-white sm:block"
            >
              Check a receipt
            </Link>
            {user ? (
              <Link
                to="/app"
                className="rounded-lg bg-white px-4 py-2 text-sm font-medium text-slate-900 hover:bg-slate-100"
              >
                Dashboard
              </Link>
            ) : (
              <>
                <Link to="/login" className="rounded-lg px-3 py-2 text-sm text-slate-300 hover:text-white">
                  Sign in
                </Link>
                <Link
                  to="/register"
                  className="rounded-lg bg-white px-4 py-2 text-sm font-medium text-slate-900 hover:bg-slate-100"
                >
                  Get started
                </Link>
              </>
            )}
          </nav>
        </header>

        <section className="mx-auto grid max-w-6xl items-center gap-12 px-4 pb-20 pt-10 sm:px-6 lg:grid-cols-2 lg:pb-28 lg:pt-16">
          <div>
            <p className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/5 px-3 py-1 text-xs font-medium text-brand-200">
              <ShieldCheck className="h-3.5 w-3.5" aria-hidden />
              Zero-knowledge credentials
            </p>
            <h1 className="mt-5 text-4xl font-semibold leading-tight tracking-tight sm:text-5xl">
              Prove it.
              <br />
              <span className="text-brand-300">Don&apos;t reveal it.</span>
            </h1>
            <p className="mt-5 max-w-xl text-lg leading-relaxed text-slate-300">
              ProofPass lets people prove facts about themselves - their age, membership or
              student status - without handing over the documents behind them.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link
                to={cta}
                className="inline-flex items-center gap-2 rounded-lg bg-brand-500 px-5 py-3 text-sm font-semibold text-ink hover:bg-brand-400"
              >
                {user ? "Open dashboard" : "Create a free account"}
                <ArrowRight className="h-4 w-4" aria-hidden />
              </Link>
              <a
                href="#how"
                className="inline-flex items-center rounded-lg border border-white/20 px-5 py-3 text-sm font-semibold text-white hover:bg-white/5"
              >
                How it works
              </a>
            </div>
          </div>

          <div className="mx-auto w-full max-w-md" aria-hidden>
            <div className="rounded-2xl border border-white/10 bg-gradient-to-br from-brand-700 to-brand-900 p-6 shadow-2xl">
              <div className="flex items-center justify-between text-xs text-brand-100">
                <span className="font-medium uppercase tracking-wider">Verification request</span>
                <span className="rounded-full bg-white/15 px-2 py-0.5">Riverside Cinema</span>
              </div>
              <p className="mt-5 text-xl font-semibold">Age is at least 18</p>
              <div className="mt-5 space-y-2.5 rounded-xl bg-black/20 p-4 text-sm">
                <p className="mb-1 text-xs font-medium uppercase tracking-wider text-brand-200">
                  What the verifier sees
                </p>
                <p className="flex items-center gap-2">
                  <Check className="h-4 w-4 text-emerald-300" /> Condition satisfied
                </p>
                <p className="flex items-center gap-2">
                  <Check className="h-4 w-4 text-emerald-300" /> Issued by City Registry
                </p>
                <p className="flex items-center gap-2">
                  <Check className="h-4 w-4 text-emerald-300" /> Not revoked, not expired
                </p>
                <p className="flex items-center gap-2 text-brand-100/70">
                  <X className="h-4 w-4 text-red-300" /> Name, date of birth, ID number
                </p>
              </div>
              <div className="mt-5 flex items-center justify-between text-xs text-brand-100">
                <span className="font-mono">PP-7KQ2-M9XT-4HBC</span>
                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-400/20 px-2 py-0.5 font-medium text-emerald-200">
                  <ShieldCheck className="h-3.5 w-3.5" /> Verified
                </span>
              </div>
            </div>
          </div>
        </section>
      </div>

      <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6 lg:py-20">
        <h2 className="text-3xl font-semibold tracking-tight text-slate-900">
          Three roles, one account
        </h2>
        <div className="mt-10 grid gap-6 md:grid-cols-3">
          {ROLES.map(({ icon: Icon, title, text }) => (
            <div key={title} className="rounded-xl border border-slate-200 p-6">
              <span className="grid h-10 w-10 place-items-center rounded-lg bg-brand-50 text-brand-700">
                <Icon className="h-5 w-5" aria-hidden />
              </span>
              <h3 className="mt-4 font-semibold text-slate-900">{title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">{text}</p>
            </div>
          ))}
        </div>
      </section>

        <section id="how" className="border-y border-slate-200 bg-slate-50">
          <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6 lg:py-20">
            <h2 className="text-3xl font-semibold tracking-tight text-slate-900">How it works</h2>
            <ol className="mt-10 grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
              {STEPS.map(([title, text], i) => (
                <li key={title}>
                  <span className="grid h-9 w-9 place-items-center rounded-full bg-brand-700 text-sm font-semibold text-white">
                    {i + 1}
                  </span>
                  <h3 className="mt-4 font-semibold text-slate-900">{title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-slate-600">{text}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

          <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6 lg:py-20">
            <h2 className="text-3xl font-semibold tracking-tight text-slate-900">
              Privacy enforced by mathematics
            </h2>
            <div className="mt-10 grid gap-x-8 gap-y-10 sm:grid-cols-2 lg:grid-cols-3">
              {FEATURES.map(({ icon: Icon, title, text }) => (
                <div key={title} className="flex gap-4">
                  <Icon className="mt-0.5 h-5 w-5 shrink-0 text-brand-700" aria-hidden />
                  <div>
                    <h3 className="font-semibold text-slate-900">{title}</h3>
                    <p className="mt-1 text-sm leading-relaxed text-slate-600">{text}</p>
                  </div>
                </div>
              ))}
            </div>
          </section>

          <section className="bg-ink">
            <div className="mx-auto flex max-w-6xl flex-col items-start justify-between gap-6 px-4 py-14 sm:px-6 md:flex-row md:items-center">
              <div>
                <h2 className="text-2xl font-semibold text-white">Try the full flow in five minutes</h2>
                <p className="mt-2 text-slate-300">
                  Create an issuer, issue yourself a credential and verify it with a real proof.
                </p>
              </div>
              <Link
                to={cta}
                className="inline-flex shrink-0 items-center gap-2 rounded-lg bg-brand-500 px-5 py-3 text-sm font-semibold text-ink hover:bg-brand-400"
              >
                Get started <ArrowRight className="h-4 w-4" aria-hidden />
              </Link>
            </div>
          </section>

          <footer className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-8 text-sm text-slate-500 sm:px-6">
            <Logo />
            <div className="flex gap-6">
              <Link to="/receipt" className="hover:text-slate-800">
                Check a receipt
              </Link>
              <Link to="/login" className="hover:text-slate-800">
                Sign in
              </Link>
            </div>
          </footer>
    </div>
  );
}