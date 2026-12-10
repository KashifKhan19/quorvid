import { useEffect, useState } from "react";
import { api } from "../../api";
import Icon from "../Icon";

// One shared request for every CostHint on every page -- prices rarely change, and the
// result is per-user (admins/billing-off get charged:false), so it's fetched once per
// page load rather than per component.
let costsPromise = null;
function loadCosts() {
  if (!costsPromise) {
    costsPromise = api.billingCosts().catch(() => {
      costsPromise = null; // let a later mount retry after a transient failure
      return { charged: false, costs: {} };
    });
  }
  return costsPromise;
}

/** "Uses 10 credits" line shown next to a Generate button. Renders nothing for users who
 *  aren't charged (billing off, admins) or for features with no/zero price. `count`
 *  multiplies the price for batch features charged per item. */
export default function CostHint({ feature, count = 1, unit }) {
  const [data, setData] = useState(null);

  useEffect(() => {
    let live = true;
    loadCosts().then((d) => live && setData(d));
    return () => { live = false; };
  }, []);

  const cost = data?.charged ? data.costs?.[feature] : null;
  if (!cost) return null;

  const total = cost * Math.max(1, count);
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13, color: "var(--text-dim)" }}>
      <Icon name="zap" size={13} stroke={2.2} />
      <span>
        Uses <strong style={{ color: "var(--text)" }}>{total} credit{total === 1 ? "" : "s"}</strong>
        {count > 1 ? ` (${cost} each × ${count})` : unit ? ` ${unit}` : ""}
      </span>
    </div>
  );
}
