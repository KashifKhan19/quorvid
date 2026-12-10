import { useEffect, useState } from "react";
import { api } from "../../api";
import Icon from "../Icon";

/** The live price of whatever is on screen right now. The server works the number out with the
 *  same code that charges it (POST /api/billing/quote), so what is shown is what is deducted.
 *  `body` is the quote request; it is re-asked (debounced) whenever it changes. Returns null until
 *  there's an answer, or when the price can't be fetched -- the page just shows no hint then. */
export function useQuote(body) {
  const [quote, setQuote] = useState(null);
  const key = JSON.stringify(body);

  useEffect(() => {
    let live = true;
    const timer = setTimeout(() => {
      api.billingQuote(JSON.parse(key))
        .then((q) => live && setQuote(q))
        .catch(() => live && setQuote(null));
    }, 350);
    return () => { live = false; clearTimeout(timer); };
  }, [key]);

  return quote;
}

/** "Uses 14 credits" with what it is made of, plus how many free daily credits are left.
 *  Renders nothing for users who aren't charged (billing off, admins). */
export default function QuoteHint({ quote, showFree = false }) {
  if (!quote || !quote.charged) return null;

  const free = quote.free;
  const covered = quote.covered || 0;
  const allFree = quote.credits === 0 && covered > 0;
  const parts = (quote.lines || []).filter((l) => l.credits > 0);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 13, color: "var(--text-dim)" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
        <Icon name="zap" size={13} stroke={2.2} />
        {allFree ? (
          <span>
            <strong style={{ color: "var(--success, var(--text))" }}>Free</strong>
            {` — covered by your free daily credits (${covered})`}
          </span>
        ) : (
          <span>
            Uses <strong style={{ color: "var(--text)" }}>{quote.credits} credit{quote.credits === 1 ? "" : "s"}</strong>
            {covered > 0 ? ` + ${covered} free daily` : ""}
            {parts.length > 1 ? (
              <span style={{ color: "var(--text-faint)" }}> ({parts.map((l) => `${l.label}: ${l.credits}`).join(" + ")})</span>
            ) : null}
          </span>
        )}
      </div>
      {showFree && free && free.per_day > 0 && (
        <div style={{ color: "var(--text-faint)", fontSize: 12.5, paddingLeft: 19 }}>
          Free daily credits left: {free.left} of {free.per_day}. They pay for the free tools — Basic videos (Standard voice, stock footage, up to {free.max_seconds} s),
          slideshows, Standard-voice audio and translation, and shorts — and reset every day.
        </div>
      )}
    </div>
  );
}
