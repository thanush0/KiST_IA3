import { useState } from "react";
import type { FormEvent } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { PublicLayout } from "../components/Layout";
import { Alert, Button, Card, Input, PageLoader } from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { useAuth } from "../lib/auth";

/** Only same-origin absolute paths are accepted as post-login destinations. */
function safeNext(raw: string | null): string {
  return raw && raw.startsWith("/") && !raw.startsWith("//") && !raw.includes("\\") ? raw : "/app";
}

export function AuthPage({ mode }: { mode: "login" | "register" }) {
  const { user, loading, login, register } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [registrationComplete, setRegistrationComplete] = useState(false);
  const [verificationSent, setVerificationSent] = useState(false);
  const [resendMessage, setResendMessage] = useState<string | null>(null);
  const [resendBusy, setResendBusy] = useState(false);
  const rawNext = params.get("next");
  const next = safeNext(rawNext);
  const isRegister = mode === "register";

  if (loading) return <PageLoader />;
  if (user && !busy) return <Navigate to={next} replace />;

  const resendVerification = async () => {
    setResendBusy(true);
    setResendMessage(null);
    try {
      await api.post("/auth/resend-verification", { email });
      setResendMessage(
        "Request received. If your account is still pending and the cooldown has elapsed, a new link will be sent.",
      );
    } catch (err) {
      setResendMessage(errorMessage(err));
    } finally {
      setResendBusy(false);
    }
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setResendMessage(null);
    if (isRegister && password.length < 10) {
      setError("Choose a password with at least 10 characters.");
      return;
    }
    setBusy(true);
    try {
      if (isRegister) {
        const result = await register(name, email, password);
        setVerificationSent(result.verification_sent);
        setRegistrationComplete(true);
        setBusy(false);
        return;
      }
      await login(email, password);
      navigate(next, { replace: true });
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };

  if (registrationComplete) {
    return (
      <PublicLayout>
        <Card className="mx-auto max-w-md p-6 sm:p-8">
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Check your college email
          </h1>
          <p className="mt-3 text-sm text-slate-600">
            Your student account has been created for <strong>{email}</strong>. {verificationSent
              ? "Open the verification link sent to this address. After verification, return here and sign in manually."
              : "The application could not confirm email delivery. Request another link after the resend cooldown, then sign in manually after verifying."} Registration does not sign you in automatically.
          </p>
          {!verificationSent && (
            <div className="mt-4">
              <Alert>
                Email delivery was not confirmed. Check the address and mail configuration before
                requesting another link.
              </Alert>
            </div>
          )}
          {resendMessage && <div className="mt-4"><Alert>{resendMessage}</Alert></div>}
          <Button
            type="button"
            variant="secondary"
            className="mt-5 w-full"
            onClick={resendVerification}
            loading={resendBusy}
          >
            Request another verification email
          </Button>
          <p className="mt-5 text-center text-sm text-slate-500">
            Already verified?{" "}
            <Link to="/login" className="font-medium text-brand-700 hover:text-brand-800">
              Sign in
            </Link>
          </p>
        </Card>
      </PublicLayout>
    );
  }

  const other = isRegister ? "/login" : "/register";
  const otherLink = `${other}${rawNext ? `?next=${encodeURIComponent(next)}` : ""}`;

  return (
    <PublicLayout>
      <Card className="mx-auto max-w-md p-6 sm:p-8">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          {isRegister ? "Create your account" : "Welcome back"}
        </h1>
        <p className="mt-1.5 text-sm text-slate-500">
          {isRegister
            ? "Create a student account connected to your approved college."
            : "Sign in to your ProofPass account."}
        </p>
        {isRegister && (
          <p className="mt-3 rounded-lg bg-slate-50 p-3 text-sm text-slate-600">
            Student registration is available only for email domains approved by your college and
            ProofPass administrators. Your college must also be approved.
          </p>
        )}

        <form onSubmit={submit} className="mt-6 space-y-4" noValidate={false}>
          {error && <Alert>{error}</Alert>}
          {resendMessage && <Alert>{resendMessage}</Alert>}
          {isRegister && (
            <Input
              label="Full name"
              autoComplete="name"
              required
              maxLength={100}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          )}
          <Input
            label="Email"
            type="email"
            autoComplete="email"
            required
            maxLength={254}
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            hint={isRegister ? "Use the email domain approved for your college." : undefined}
          />
          <Input
            label="Password"
            type="password"
            autoComplete={isRegister ? "new-password" : "current-password"}
            required
            minLength={isRegister ? 10 : undefined}
            maxLength={128}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            hint={
              isRegister
                ? "At least 10 characters. It also encrypts your wallet key - there is no password reset."
                : undefined
            }
          />
          <Button type="submit" loading={busy} className="w-full">
            {isRegister ? "Create account" : "Sign in"}
          </Button>
          {!isRegister && error && (
            <Button
              type="button"
              variant="secondary"
              className="w-full"
              onClick={resendVerification}
              loading={resendBusy}
              disabled={!email.trim()}
            >
              Resend verification email
            </Button>
          )}
        </form>

        <p className="mt-6 text-center text-sm text-slate-500">
          {isRegister ? "Already have an account?" : "New to ProofPass?"}{" "}
          <Link to={otherLink} className="font-medium text-brand-700 hover:text-brand-800">
            {isRegister ? "Sign in" : "Create an account"}
          </Link>
        </p>
        {isRegister && (
          <p className="mt-2 text-center text-sm text-slate-500">
            Running a business?{" "}
            <Link to="/register/merchant" className="font-medium text-brand-700 hover:text-brand-800">
              Register as a merchant
            </Link>
          </p>
        )}
      </Card>
    </PublicLayout>
  );
}