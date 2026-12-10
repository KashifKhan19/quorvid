import { useEffect, useState } from "react";
import { api } from "../api";
import { ErrorBox } from "../ui";

export default function PricingPage() {
  return (
    <div>
      <h2 style={{ marginBottom: 4 }}>Pricing</h2>
      <p style={{ color: "var(--text-dim)", fontSize: 13.5, marginBottom: 24 }}>
        Everything here is live config -- no redeploy needed. Set a feature's cost to 0 to make it free.
      </p>

      <SiteConfigSection />
      <CostsSection />
      <PackagesSection />
    </div>
  );
}

function SiteConfigSection() {
  const [config, setConfig] = useState(null);
  const [error, setError] = useState(null);
  const [saving, setSaving] = useState(false);
  const [draft, setDraft] = useState({});

  function reload() {
    api.getSiteConfig().then((c) => { setConfig(c); setDraft(c); }).catch((e) => setError(e.message));
  }
  useEffect(reload, []);

  async function save() {
    setSaving(true);
    setError(null);
    try {
      const fields = {};
      for (const k of Object.keys(draft)) {
        if (draft[k] !== config[k]) fields[k] = Number(draft[k]);
      }
      if (Object.keys(fields).length === 0) return;
      const updated = await api.updateSiteConfig(fields);
      setConfig(updated);
      setDraft(updated);
    } catch (e) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  }

  if (!config) return null;

  return (
    <div className="card" style={{ marginBottom: 20 }}>
      <h3 style={{ fontSize: 15, marginBottom: 14 }}>Signup & referral</h3>
      {error && <div style={{ marginBottom: 12 }}><ErrorBox message={error} /></div>}
      <div style={{ display: "flex", gap: 20, flexWrap: "wrap", marginBottom: 14 }}>
        <Field
          label="Signup bonus (credits)" value={draft.signup_bonus_credits}
          onChange={(v) => setDraft({ ...draft, signup_bonus_credits: v })}
        />
        <Field
          label="Free credits per day (free tools only)" value={draft.free_daily_credits}
          onChange={(v) => setDraft({ ...draft, free_daily_credits: v })}
        />
        <Field
          label="Longest free Basic video (seconds)" value={draft.free_basic_max_seconds}
          onChange={(v) => setDraft({ ...draft, free_basic_max_seconds: v })}
        />
        <Field
          label="Referrer reward (%)" value={draft.referral_reward_percent}
          onChange={(v) => setDraft({ ...draft, referral_reward_percent: v })}
        />
        <Field
          label="Referee discount (%)" value={draft.referral_discount_percent}
          onChange={(v) => setDraft({ ...draft, referral_discount_percent: v })}
        />
      </div>
      <button className="btn btn-primary" onClick={save} disabled={saving}>
        {saving ? "Saving..." : "Save"}
      </button>
    </div>
  );
}

function Field({ label, value, onChange }) {
  return (
    <div>
      <label style={{ display: "block", fontSize: 12, color: "var(--text-faint)", marginBottom: 5 }}>{label}</label>
      <input type="number" value={value ?? ""} onChange={(e) => onChange(e.target.value)} style={{ width: 140 }} />
    </div>
  );
}

function CostsSection() {
  const [costs, setCosts] = useState(null);
  const [error, setError] = useState(null);
  const [savingKey, setSavingKey] = useState(null);

  function reload() {
    api.listCosts().then(setCosts).catch((e) => setError(e.message));
  }
  useEffect(reload, []);

  async function save(featureKey, cost) {
    setSavingKey(featureKey);
    setError(null);
    try {
      await api.updateCost(featureKey, Number(cost));
      reload();
    } catch (e) {
      setError(e.message);
    } finally {
      setSavingKey(null);
    }
  }

  return (
    <div className="card table-wrap" style={{ marginBottom: 20, padding: 0 }}>
      <div style={{ padding: "16px 20px 4px" }}>
        <h3 style={{ fontSize: 15 }}>Credit cost per feature</h3>
      </div>
      {error && <div style={{ margin: "0 20px 12px" }}><ErrorBox message={error} /></div>}
      {!costs ? (
        <p style={{ color: "var(--text-faint)", padding: 20 }}>Loading...</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Feature</th>
              <th>Credits</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {costs.map((c) => (
              <CostRow key={c.feature_key} cost={c} saving={savingKey === c.feature_key} onSave={save} />
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

function CostRow({ cost, saving, onSave }) {
  const [value, setValue] = useState(cost.cost);
  return (
    <tr style={{ opacity: saving ? 0.5 : 1 }}>
      <td>{cost.label} <span style={{ color: "var(--text-faint)", fontSize: 11.5 }}>({cost.feature_key})</span></td>
      <td>
        <input type="number" min={0} value={value} onChange={(e) => setValue(e.target.value)} style={{ width: 90 }} />
      </td>
      <td>
        <button className="btn" disabled={saving || Number(value) === cost.cost} onClick={() => onSave(cost.feature_key, value)}>
          Save
        </button>
      </td>
    </tr>
  );
}

function PackagesSection() {
  const [packages, setPackages] = useState(null);
  const [error, setError] = useState(null);
  const [showCreate, setShowCreate] = useState(false);

  function reload() {
    api.listPackages().then(setPackages).catch((e) => setError(e.message));
  }
  useEffect(reload, []);

  async function toggleActive(pkg) {
    try {
      await api.updatePackage(pkg.id, { active: !pkg.active });
      reload();
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <div className="card table-wrap" style={{ padding: 0 }}>
      <div style={{ padding: "16px 20px 4px", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <h3 style={{ fontSize: 15 }}>Credit packages</h3>
        <button className="btn" onClick={() => setShowCreate(!showCreate)}>{showCreate ? "Cancel" : "+ New package"}</button>
      </div>
      {error && <div style={{ margin: "0 20px 12px" }}><ErrorBox message={error} /></div>}
      {showCreate && <CreatePackageForm onDone={() => { setShowCreate(false); reload(); }} />}
      {!packages ? (
        <p style={{ color: "var(--text-faint)", padding: 20 }}>Loading...</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Credits</th>
              <th>Price</th>
              <th>Per credit</th>
              <th>Active</th>
            </tr>
          </thead>
          <tbody>
            {packages.map((p) => (
              <tr key={p.id}>
                <td>{p.name}</td>
                <td>{p.credits}</td>
                <td>${(p.price_cents / 100).toFixed(2)}</td>
                <td style={{ color: "var(--text-faint)" }}>${(p.price_cents / 100 / p.credits).toFixed(3)}</td>
                <td>
                  <button className={`btn ${p.active ? "" : "btn-danger"}`} onClick={() => toggleActive(p)}>
                    {p.active ? "Active" : "Inactive"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

function CreatePackageForm({ onDone }) {
  const [name, setName] = useState("");
  const [credits, setCredits] = useState("");
  const [price, setPrice] = useState("");
  const [error, setError] = useState(null);
  const [saving, setSaving] = useState(false);

  async function create() {
    if (!name || !credits || !price) {
      setError("Fill in all fields.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await api.createPackage({ name, credits: Number(credits), price_cents: Math.round(Number(price) * 100) });
      onDone();
    } catch (e) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div style={{ display: "flex", gap: 10, alignItems: "flex-end", flexWrap: "wrap", padding: "0 20px 16px" }}>
      <div>
        <label style={{ display: "block", fontSize: 12, color: "var(--text-faint)", marginBottom: 5 }}>Name</label>
        <input value={name} onChange={(e) => setName(e.target.value)} style={{ width: 140 }} />
      </div>
      <div>
        <label style={{ display: "block", fontSize: 12, color: "var(--text-faint)", marginBottom: 5 }}>Credits</label>
        <input type="number" value={credits} onChange={(e) => setCredits(e.target.value)} style={{ width: 100 }} />
      </div>
      <div>
        <label style={{ display: "block", fontSize: 12, color: "var(--text-faint)", marginBottom: 5 }}>Price ($)</label>
        <input type="number" step="0.01" value={price} onChange={(e) => setPrice(e.target.value)} style={{ width: 100 }} />
      </div>
      <button className="btn btn-primary" onClick={create} disabled={saving}>{saving ? "Creating..." : "Create"}</button>
      {error && <span style={{ color: "var(--danger)", fontSize: 12.5 }}>{error}</span>}
    </div>
  );
}
