import { useState, FormEvent } from "react";
import { AlertTriangle, CheckCircle2, Save } from "lucide-react";
import { ALLERGEN_OPTIONS, api, ApiError, INDIAN_CITIES, Profile } from "../api";

interface Props {
  profile: Profile;
  onUpdated: (p: Profile) => void;
}

export function ProfileView({ profile, onUpdated }: Props) {
  const [name, setName] = useState(profile.name);
  const [city, setCity] = useState(profile.city || "Bengaluru");
  const [address, setAddress] = useState(profile.address || "");
  const [diet, setDiet] = useState<Profile["diet"]>(profile.diet);
  const [allergens, setAllergens] = useState<string[]>(profile.allergens || []);
  const [budget, setBudget] = useState(profile.default_budget != null ? String(profile.default_budget) : "");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  function toggleAllergen(item: string) {
    setAllergens((prev) => (prev.includes(item) ? prev.filter((a) => a !== item) : [...prev, item]));
  }

  async function handleSave(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setStatus(null);
    try {
      const updated = await api.updateProfile({
        name: name.trim(),
        city,
        address: address.trim(),
        diet,
        allergens,
        default_budget: budget.trim() ? Number(budget) : null,
      });
      onUpdated(updated);
      setStatus({
        kind: "ok",
        text: "Profile saved. Guardrails will immediately enforce these rules on cart, preview, and checkout.",
      });
    } catch (err) {
      setStatus({ kind: "err", text: err instanceof ApiError ? err.message : "Failed to save profile." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="stack-md" style={{ maxInlineSize: "640px" }}>
      <div>
        <h1 style={{ fontSize: "1.55rem" }}>Profile &amp; Safety Guardrails</h1>
        <p className="muted">Changes apply immediately across REST, MCP, and Genie chat (even on items already in your cart).</p>
      </div>

      <form onSubmit={handleSave} className="card stack-md">
        {status && (
          <div className={`alert ${status.kind === "ok" ? "alert-success" : "alert-error"}`} role={status.kind === "err" ? "alert" : "status"}>
            {status.kind === "ok" ? <CheckCircle2 size={16} aria-hidden="true" /> : <AlertTriangle size={16} aria-hidden="true" />}
            <span>{status.text}</span>
          </div>
        )}

        <div className="field">
          <label htmlFor="pf-name">Name</label>
          <input id="pf-name" className="input" value={name} onChange={(e) => setName(e.target.value)} required />
        </div>

        <div className="field">
          <label htmlFor="pf-email">Email</label>
          <input id="pf-email" className="input" value={profile.email} disabled />
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.75rem" }}>
          <div className="field">
            <label htmlFor="pf-city">Default city</label>
            <select id="pf-city" className="select" value={city} onChange={(e) => setCity(e.target.value)}>
              {INDIAN_CITIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="pf-diet">Diet preference</label>
            <select id="pf-diet" className="select" value={diet} onChange={(e) => setDiet(e.target.value as Profile["diet"])}>
              <option value="veg">Vegetarian (blocks meat &amp; egg)</option>
              <option value="jain">Jain (strictly Jain-friendly)</option>
              <option value="eggetarian">Eggetarian (allows egg, no meat)</option>
              <option value="nonveg">Non-veg</option>
            </select>
          </div>
        </div>

        <div className="field">
          <label htmlFor="pf-address">Delivery address</label>
          <input
            id="pf-address"
            className="input"
            autoComplete="street-address"
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            placeholder="Street, area, landmark"
          />
        </div>

        <div className="field">
          <label htmlFor="pf-budget">Default budget (Rs)</label>
          <input
            id="pf-budget"
            className="input tabular"
            type="number"
            min={0}
            step={50}
            value={budget}
            onChange={(e) => setBudget(e.target.value)}
          />
          <span className="field-hint">Any order above Rs 2,000 always requires explicit re-confirmation.</span>
        </div>

        <fieldset style={{ border: 0, padding: 0, margin: 0 }} className="field">
          <legend style={{ fontSize: "0.85rem", fontWeight: 600, marginBottom: "0.3rem" }}>Blocked allergens</legend>
          <div className="chip-group">
            {ALLERGEN_OPTIONS.map((a) => (
              <button
                key={a}
                type="button"
                className="chip"
                aria-pressed={allergens.includes(a)}
                onClick={() => toggleAllergen(a)}
              >
                {a.replace("_", " ")}
              </button>
            ))}
          </div>
        </fieldset>

        <div style={{ display: "flex", justifyContent: "flex-end" }}>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            <Save size={16} aria-hidden="true" />
            {busy ? "Saving..." : "Save Profile"}
          </button>
        </div>
      </form>
    </section>
  );
}
