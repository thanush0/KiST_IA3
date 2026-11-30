import { GraduationCap, Minus, Plus, ShoppingCart } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { CheckAnswer } from "../components/CheckAnswer";
import { PublicLayout } from "../components/Layout";
import { Alert, Badge, Button, Card, PageLoader, useLoad } from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { useAuth } from "../lib/auth";
import { PRODUCTS, cartTotals, discountedPrice, formatPrice } from "../lib/shop";
import type { PublicCheck, ShopInfo } from "../lib/types";

type Discount =
  | { state: "none" }
  | { state: "verifying"; checkId: string }
  | { state: "eligible"; checkId: string }
  | { state: "denied"; checkId: string };

/**
 * A DEMONSTRATION shop with sample products. It exists to show the student flow end to end.
 * It is not a real store, and it does not mean any external site supports ProofPass: a real
 * merchant has to create checks from its own server through the verifier API.
 */
export function ShopPage() {
  const { merchantId } = useParams<{ merchantId: string }>();
  const { user } = useAuth();
  const shop = useLoad(() => api.get<{ shop: ShopInfo }>(`/shops/${merchantId}`), [merchantId]);
  const [cart, setCart] = useState<Record<string, number>>({});
  const [discount, setDiscount] = useState<Discount>({ state: "none" });
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [ordered, setOrdered] = useState(false);

  if (shop.loading) {
    return (
      <PublicLayout>
        <PageLoader label="Loading shop" />
      </PublicLayout>
    );
  }
  if (shop.error || !shop.data) {
    return (
      <PublicLayout>
        <Alert>
          {shop.error ?? "Shop not found."} The demonstration shop is only available for approved
          merchants.
        </Alert>
      </PublicLayout>
    );
  }
  const info = shop.data.shop;

  const startVerification = async () => {
    setBusy(true);
    setProblem(null);
    try {
      // The browser names only the shop; the server picks the rule, expiry and nonce.
      const res = await api.post<{ check_id: string }>(`/shops/${info.merchant_id}/checks`);
      setDiscount({ state: "verifying", checkId: res.check_id });
    } catch (err) {
      setProblem(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  // The discount follows the server's verdict, re-read after the proof flow finishes.
  const confirm = async (checkId: string) => {
    try {
      const res = await api.get<{ check: PublicCheck }>(`/checks/${checkId}`);
      setDiscount({
        state: res.check.eligibility === "ELIGIBLE" ? "eligible" : "denied",
        checkId,
      });
    } catch {
      setDiscount({ state: "denied", checkId });
    }
  };

  const lines = PRODUCTS.filter((p) => cart[p.id]).map((p) => ({
    ...p,
    quantity: cart[p.id],
  }));
  const eligible = discount.state === "eligible";
  const totals = cartTotals(lines, info.discount_percent, eligible);
  const change = (id: string, delta: number) =>
    setCart((c) => {
      const quantity = Math.min(9, Math.max(0, (c[id] ?? 0) + delta));
      return { ...c, [id]: quantity };
    });

  return (
    <PublicLayout>
      <div className="mb-6">
        <Alert tone="info">
          <strong>Demonstration only.</strong> This is a simulated shop with sample products and
          no real checkout. It shows how a student proves eligibility; it does not mean any real
          website supports ProofPass.
        </Alert>
      </div>

      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{info.name}</h1>
          <p className="mt-1 text-sm text-slate-500">
            {info.category}
            {info.description ? ` · ${info.description}` : ""}
          </p>
        </div>
        {info.discount_available ? (
          <Badge tone="brand">Student discount: {info.discount_percent}% off</Badge>
        ) : (
          <Badge>No student discount configured</Badge>
        )}
      </div>

      <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
        <ul className="grid gap-4 sm:grid-cols-2" role="list">
          {PRODUCTS.map((p) => (
            <li key={p.id}>
              <Card className="flex h-full flex-col p-5">
                <h2 className="font-semibold text-slate-900">{p.name}</h2>
                <p className="mt-1 flex-1 text-sm text-slate-500">{p.description}</p>
                <p className="mt-3 flex items-baseline gap-2">
                  {eligible ? (
                    <>
                      <span className="text-lg font-semibold text-emerald-700">
                        {formatPrice(discountedPrice(p.priceCents, info.discount_percent))}
                      </span>
                      <span className="text-sm text-slate-400 line-through">
                        {formatPrice(p.priceCents)}
                      </span>
                    </>
                  ) : (
                    <span className="text-lg font-semibold text-slate-900">
                      {formatPrice(p.priceCents)}
                    </span>
                  )}
                </p>
                <Button
                  variant="secondary"
                  size="sm"
                  className="mt-3"
                  onClick={() => change(p.id, 1)}
                  disabled={ordered}
                >
                  <Plus className="h-3.5 w-3.5" aria-hidden /> Add to cart
                </Button>
              </Card>
            </li>
          ))}
        </ul>

        <aside className="space-y-4">
          <Card className="p-5">
            <h2 className="flex items-center gap-2 font-semibold text-slate-900">
              <ShoppingCart className="h-4 w-4" aria-hidden /> Cart
            </h2>
            {lines.length === 0 ? (
              <p className="mt-3 text-sm text-slate-500">Your cart is empty.</p>
            ) : (
              <ul className="mt-3 space-y-2" role="list">
                {lines.map((l) => (
                  <li key={l.id} className="flex items-center justify-between gap-2 text-sm">
                    <span className="min-w-0 truncate text-slate-700">{l.name}</span>
                    <span className="flex shrink-0 items-center gap-1">
                      <button
                        type="button"
                        aria-label={`Remove one ${l.name}`}
                        onClick={() => change(l.id, -1)}
                        disabled={ordered}
                        className="rounded p-1 text-slate-500 hover:bg-slate-100"
                      >
                        <Minus className="h-3.5 w-3.5" />
                      </button>
                      <span className="w-4 text-center tabular-nums">{l.quantity}</span>
                      <button
                        type="button"
                        aria-label={`Add one ${l.name}`}
                        onClick={() => change(l.id, 1)}
                        disabled={ordered}
                        className="rounded p-1 text-slate-500 hover:bg-slate-100"
                      >
                        <Plus className="h-3.5 w-3.5" />
                      </button>
                    </span>
                  </li>
                ))}
              </ul>
            )}
            <dl className="mt-4 space-y-1 border-t border-slate-100 pt-3 text-sm">
              <div className="flex justify-between">
                <dt className="text-slate-500">Subtotal</dt>
                <dd className="tabular-nums">{formatPrice(totals.subtotalCents)}</dd>
              </div>
              {eligible && (
                <div className="flex justify-between text-emerald-700">
                  <dt>Student discount ({info.discount_percent}%)</dt>
                  <dd className="tabular-nums">−{formatPrice(totals.discountCents)}</dd>
                </div>
              )}
              <div className="flex justify-between font-semibold text-slate-900">
                <dt>Total</dt>
                <dd className="tabular-nums">{formatPrice(totals.totalCents)}</dd>
              </div>
            </dl>
            {ordered ? (
              <p className="mt-4 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">
                Demo order placed. Nothing was charged and nothing was shipped.
              </p>
            ) : (
              <Button
                className="mt-4 w-full"
                disabled={lines.length === 0}
                onClick={() => setOrdered(true)}
              >
                Place demo order
              </Button>
            )}
          </Card>

          <Card className="p-5">
            <h2 className="flex items-center gap-2 font-semibold text-slate-900">
              <GraduationCap className="h-4 w-4" aria-hidden /> Student discount
            </h2>
            {!info.discount_available ? (
              <p className="mt-2 text-sm text-slate-500">
                This shop does not offer a student discount right now.
              </p>
            ) : discount.state === "eligible" ? (
              <p className="mt-2 text-sm text-emerald-800">
                <strong>Eligibility confirmed.</strong> The {info.discount_percent}% discount is
                applied to your cart.
              </p>
            ) : discount.state === "denied" ? (
              <div className="mt-2 space-y-3">
                <Alert tone="info">
                  <strong>Not eligible.</strong> The discount was not applied.
                </Alert>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => setDiscount({ state: "none" })}
                >
                  Try again
                </Button>
              </div>
            ) : (
              <>
                <p className="mt-2 text-sm text-slate-600">
                  Prove you are eligible
                  {info.claim && info.claim.conditions.length > 0
                    ? ` (${info.claim.conditions.join("; ")})`
                    : ""}{" "}
                  with a {info.claim?.credential_type ?? "credential"} from{" "}
                  {info.claim?.issuer ?? "your college"}. {info.name} only learns yes or no.
                </p>
                {problem && (
                  <div className="mt-3">
                    <Alert>{problem}</Alert>
                  </div>
                )}
                {!user ? (
                  <Link
                    to={`/login?next=${encodeURIComponent(`/shop/${info.merchant_id}`)}`}
                    className="mt-4 inline-block text-sm font-medium text-brand-700 hover:text-brand-800"
                  >
                    Sign in with your student account
                  </Link>
                ) : user.role !== "student" ? (
                  <p className="mt-3 text-sm text-slate-500">
                    Only a student account can verify student eligibility.
                  </p>
                ) : (
                  discount.state === "none" && (
                    <Button className="mt-4 w-full" loading={busy} onClick={startVerification}>
                      Verify student discount
                    </Button>
                  )
                )}
              </>
            )}
          </Card>
        </aside>
      </div>

      {discount.state !== "none" && (
        <div className="mt-8 border-t border-slate-200 pt-8">
          <div className="mx-auto max-w-2xl">
            <CheckAnswer
              checkId={discount.checkId}
              next={`/shop/${info.merchant_id}`}
              onSettled={() => void confirm(discount.checkId)}
            />
          </div>
        </div>
      )}
    </PublicLayout>
  );
}
