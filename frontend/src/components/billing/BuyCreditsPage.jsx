import { useEffect, useState } from "react";
import { api } from "../../api";
import Card from "../Card";
import { openPaddleCheckout } from "../../lib/paddle";
import { LEGAL_LINKS } from "../../lib/site";

export default function BuyCreditsPage({ user, purchaseStatus, onRefreshUser }) {
  const [config, setConfig] = useState(null);
  const [packages, setPackages] = useState(null);
  const [history, setHistory] = useState(null);
  const [error, setError] = useState(null);
  const [buyingId, setBuyingId] = useState(null);
  const [openingPortal, setOpeningPortal] = useState(false);
  const [paidNotice, setPaidNotice] = useState(null); // shown after the payment box reports success
  const [confirmRefundId, setConfirmRefundId] = useState(null); // purchase awaiting "yes, refund it"
  const [refundingId, setRefundingId] = useState(null);

  useEffect(() => {
    api.billingConfig().then(setConfig).catch(() => setConfig({ billing_configured: false }));
    api.billingPackages().then(setPackages).catch((e) => setError(e.message));
    api.billingHistory().then(setHistory).catch(() => {});
  }, []);

  // `user` can transiently be null even while this page is mounted -- App.jsx re-fetches
  // it after a Stripe redirect (to pick up the new balance), and that fetch can fail
  // (a network blip, a brief 5xx, rate limiting) without the page having unmounted yet.
  // Bail out to a plain loading state rather than trust the prop is always populated --
  // the alternative (reading user.credit_balance directly) is a real crash, confirmed
  // live while testing this exact page.
  if (!user) {
    return <p style={{ color: "var(--text-faint)" }}>Loading...</p>;
  }

  // The payment box says "done". Ask OUR server to confirm with Paddle (it re-checks the payment itself, then
  // credits the account), then refresh the balance and history. Retried briefly in case Paddle is a moment behind.
  async function finishPaddlePurchase(txnId) {
    setPaidNotice("Payment received — adding your credits...");
    for (let attempt = 0; attempt < 6; attempt += 1) {
      try {
        const r = await api.paddleConfirm(txnId);
        if (r.credited) {
          setPaidNotice("Payment complete — your credits have been added. Thank you!");
          onRefreshUser?.();
          api.billingHistory().then(setHistory).catch(() => {});
          setBuyingId(null);
          return;
        }
      } catch {
        // transient — try again
      }
      await new Promise((res) => setTimeout(res, 2000));
    }
    setPaidNotice("Your payment went through, but crediting is taking longer than usual. Refresh in a minute — if the credits are still missing, contact support.");
    setBuyingId(null);
  }

  async function buy(pkg) {
    setBuyingId(pkg.id);
    setError(null);
    try {
      const checkout = await api.createCheckout(pkg.id);
      if (checkout.provider === "paddle") {
        // Paddle's payment box opens on top of this page; card details go straight to Paddle.
        await openPaddleCheckout({
          transactionId: checkout.transaction_id, clientToken: checkout.client_token,
          environment: checkout.environment, email: checkout.email,
          onClosed: () => setBuyingId(null),
          onCompleted: (txnId) => finishPaddlePurchase(txnId || checkout.transaction_id),
        });
        return;
      }
      window.location.href = checkout.checkout_url; // Stripe's own hosted page -- this app never sees card details
    } catch (e) {
      setError(e.message);
      setBuyingId(null);
    }
  }

  async function submitRefund(purchase) {
    setRefundingId(purchase.id);
    setError(null);
    try {
      const r = await api.requestRefund(purchase.id);
      setPaidNotice(r.message);
      onRefreshUser?.(); // the credits are put on hold straight away
      api.billingHistory().then(setHistory).catch(() => {});
    } catch (e) {
      setError(e.message);
    } finally {
      setRefundingId(null);
      setConfirmRefundId(null);
    }
  }

  async function openPortal() {
    setOpeningPortal(true);
    setError(null);
    try {
      const { url } = await api.billingPortal();
      window.location.href = url; // Stripe's hosted portal: receipts, invoices, payment methods
    } catch (e) {
      setError(e.message);
      setOpeningPortal(false);
    }
  }

  const hasPurchases = !!history && history.purchases.some((p) => p.status === "completed");
  const eligibleForDiscount =
    !!user.referred_by && history && !history.purchases.some((p) => p.status === "completed");

  return (
    <div>
      <p style={{ color: "var(--text-dim)", fontSize: 13.5, marginBottom: 20 }}>
        Credits are spent automatically whenever you generate something — the cost depends on the feature. Your
        current balance: <strong style={{ color: "var(--text)" }}>{user.credit_balance}</strong> credits.
        {hasPurchases && (
          <>
            {" "}
            <button
              type="button" onClick={openPortal} disabled={openingPortal}
              style={{ background: "none", border: "none", padding: 0, color: "var(--accent)", fontWeight: 600, cursor: "pointer", fontSize: "inherit" }}
            >
              {openingPortal ? "Opening..." : "Receipts & billing →"}
            </button>
          </>
        )}
      </p>

      {paidNotice && <Banner tone="success">{paidNotice}</Banner>}
      {purchaseStatus === "success" && (
        <Banner tone="success">
          Payment received — your credits will land within a few seconds once Stripe confirms it. Refresh if your
          balance above doesn't update right away.
        </Banner>
      )}
      {purchaseStatus === "cancelled" && <Banner tone="neutral">Checkout was cancelled — no charge was made.</Banner>}
      {eligibleForDiscount && (
        <Banner tone="accent">
          You were referred by a friend — your first purchase automatically gets a discount at checkout.
        </Banner>
      )}
      {error && <Banner tone="danger">{error}</Banner>}

      {history?.free && history.free.per_day > 0 && <FreeDailyCard free={history.free} used={history.free_used || []} />}

      {config && !(config.billing_configured && config.purchases_open) ? (
        <Card>
          <p style={{ color: "var(--text-dim)", fontSize: 13.5 }}>
            Buying credits isn't open yet - we're finishing payment setup. It will be available soon. Your free daily credits still work.
          </p>
        </Card>
      ) : !packages ? (
        <p style={{ color: "var(--text-faint)" }}>Loading...</p>
      ) : (
        <div
          style={{
            display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(220px, 1fr))", gap: 16, marginBottom: 32,
          }}
        >
          {packages.map((pkg) => (
            <Card key={pkg.id} style={{ textAlign: "center" }}>
              <div style={{ fontSize: 13, fontWeight: 700, color: "var(--text-dim)", textTransform: "uppercase", letterSpacing: "0.04em" }}>
                {pkg.name}
              </div>
              <div style={{ fontSize: 34, fontWeight: 800, margin: "14px 0 2px" }}>{pkg.credits}</div>
              <div style={{ fontSize: 12.5, color: "var(--text-faint)", marginBottom: 18 }}>credits</div>
              <div style={{ fontSize: 22, fontWeight: 700, marginBottom: 4 }}>${(pkg.price_cents / 100).toFixed(2)}</div>
              <div style={{ fontSize: 11.5, color: "var(--text-faint)", marginBottom: 18 }}>
                ${(pkg.price_cents / 100 / pkg.credits).toFixed(3)} / credit
              </div>
              <button
                onClick={() => buy(pkg)}
                disabled={buyingId === pkg.id}
                style={{
                  width: "100%", padding: "11px 16px", borderRadius: 10, border: "none",
                  background: "var(--accent-gradient)", color: "#fff", fontWeight: 650, fontSize: 14,
                  opacity: buyingId === pkg.id ? 0.6 : 1,
                }}
              >
                {buyingId === pkg.id ? "Redirecting..." : "Buy"}
              </button>
            </Card>
          ))}
        </div>
      )}

      {history && history.purchases.length > 0 && (
        <>
          <h3 style={{ fontSize: 15, marginBottom: 4 }}>Your purchases</h3>
          <p style={{ color: "var(--text-faint)", fontSize: 12.5, marginBottom: 12 }}>
            Unused credit packs can be refunded in full within 14 days. Credits you've already used, and free credits, can't be refunded.{" "}
            <a href={LEGAL_LINKS.refund} target="_blank" rel="noopener noreferrer" style={{ color: "var(--accent)" }}>Refund Policy</a>
          </p>
          <Card style={{ padding: 0, overflow: "hidden", marginBottom: 28 }}>
            {history.purchases.slice(0, 10).map((p, i) => (
              <div
                key={p.id}
                style={{
                  display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap", padding: "12px 16px", fontSize: 13.5,
                  borderTop: i === 0 ? "none" : "1px solid var(--border-soft)",
                }}
              >
                <div style={{ flex: 1, minWidth: 180 }}>
                  <div style={{ fontWeight: 650 }}>
                    {p.credits} credits <span style={{ color: "var(--text-faint)", fontWeight: 500 }}>· ${(p.price_cents / 100).toFixed(2)}</span>
                  </div>
                  <div style={{ color: "var(--text-faint)", fontSize: 12 }}>{(p.created_at || "").slice(0, 10)}</div>
                </div>
                <div style={{ textAlign: "right", minWidth: 220 }}>
                  {p.refund_eligible && confirmRefundId !== p.id && (
                    <button type="button" className="btn" onClick={() => setConfirmRefundId(p.id)}>Request refund</button>
                  )}
                  {p.refund_eligible && confirmRefundId === p.id && (
                    <span style={{ display: "inline-flex", gap: 8, alignItems: "center", flexWrap: "wrap", justifyContent: "flex-end" }}>
                      <span style={{ fontSize: 12.5, color: "var(--text-dim)" }}>Refund ${(p.price_cents / 100).toFixed(2)} and remove these {p.credits} credits?</span>
                      <button type="button" className="btn btn-primary" disabled={refundingId === p.id} onClick={() => submitRefund(p)}>
                        {refundingId === p.id ? "Requesting..." : "Yes, refund"}
                      </button>
                      <button type="button" className="btn" disabled={refundingId === p.id} onClick={() => setConfirmRefundId(null)}>Cancel</button>
                    </span>
                  )}
                  {!p.refund_eligible && p.refund_note && (
                    <span style={{ fontSize: 12.5, color: p.status === "completed" ? "var(--text-faint)" : "var(--text-dim)" }}>{p.refund_note}</span>
                  )}
                </div>
              </div>
            ))}
          </Card>
        </>
      )}

      {history && (history.transactions.length > 0 || history.purchases.length > 0) && (
        <>
          <h3 style={{ fontSize: 15, marginBottom: 12 }}>Recent activity</h3>
          <Card style={{ padding: 0, overflow: "hidden" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
              <thead>
                <tr style={{ textAlign: "left", background: "var(--bg-elevated)" }}>
                  {["Date", "Change", "Reason", "Balance after"].map((h) => (
                    <th key={h} style={{ padding: "9px 14px", fontWeight: 650, color: "var(--text-dim)" }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {history.transactions.slice(0, 25).map((tx) => (
                  <tr key={tx.id} style={{ borderTop: "1px solid var(--border-soft)" }}>
                    <td style={{ padding: "9px 14px", color: "var(--text-faint)" }}>{(tx.created_at || "").slice(0, 16).replace("T", " ")}</td>
                    <td style={{ padding: "9px 14px", fontWeight: 650, color: tx.delta > 0 ? "var(--success)" : "var(--danger)" }}>
                      {tx.delta > 0 ? `+${tx.delta}` : tx.delta}
                    </td>
                    <td style={{ padding: "9px 14px", color: "var(--text-dim)" }}>{formatReason(tx.reason)}</td>
                    <td style={{ padding: "9px 14px" }}>{tx.balance_after}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        </>
      )}
    </div>
  );
}

function FreeDailyCard({ free, used }) {
  const now = new Date();
  const reset = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() + 1));
  const resetAt = reset.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  const pct = Math.max(0, Math.min(100, (free.left / free.per_day) * 100));
  return (
    <Card style={{ marginBottom: 20 }}>
      <div style={{ display: "flex", alignItems: "baseline", gap: 10, flexWrap: "wrap" }}>
        <h3 style={{ fontSize: 15 }}>Free daily credits</h3>
        <span style={{ fontSize: 13, color: "var(--text-dim)" }}>
          <strong style={{ color: free.left > 0 ? "var(--success)" : "var(--text)" }}>{free.left}</strong> of {free.per_day} left today
        </span>
      </div>
      <div style={{ height: 6, background: "var(--border-soft)", borderRadius: 4, margin: "10px 0" }}>
        <div style={{ height: 6, borderRadius: 4, width: `${pct}%`, background: "var(--accent-gradient)" }} />
      </div>
      <p style={{ fontSize: 12.5, color: "var(--text-faint)", lineHeight: 1.5 }}>
        You get {free.per_day} free credits every day. They refill to {free.per_day} at {resetAt} (your time), unused ones don't carry over, and they are separate from the credits you buy.
        They pay for the free tools first (Basic videos up to {free.max_seconds} s, slideshows, Standard-voice audio, shorts); anything else uses your credits.
      </p>
      {used.length > 0 && (
        <p style={{ fontSize: 12.5, color: "var(--text-dim)", marginTop: 8 }}>
          Used recently: {used.slice(0, 5).map((u) => `${u.day.slice(5)}: ${u.credits}`).join(" · ")}
        </p>
      )}
    </Card>
  );
}

function formatReason(reason) {
  return { purchase: "Purchase", spend: "Used", signup_bonus: "Signup bonus", referral_bonus: "Referral bonus", refund: "Refund (failed job)", refund_clawback: "Credits returned (purchase refunded)", refund_hold: "On hold for your refund", refund_hold_released: "Refund declined — credits restored", admin_adjustment: "Admin adjustment" }[reason] || reason;
}

function Banner({ tone, children }) {
  const colors = {
    success: { bg: "rgba(52,211,153,0.1)", fg: "var(--success)" },
    danger: { bg: "rgba(248,113,113,0.1)", fg: "var(--danger)" },
    accent: { bg: "var(--accent-soft, rgba(124,92,255,0.12))", fg: "var(--accent)" },
    neutral: { bg: "rgba(154,161,181,0.1)", fg: "var(--text-dim)" },
  }[tone];
  return (
    <div style={{ background: colors.bg, color: colors.fg, borderRadius: 10, padding: "10px 14px", fontSize: 13, marginBottom: 16 }}>
      {children}
    </div>
  );
}
