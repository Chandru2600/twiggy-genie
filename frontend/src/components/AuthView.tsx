import { useState, FormEvent } from "react";
import { AlertTriangle, ShieldCheck, Sparkles, UtensilsCrossed, Zap } from "lucide-react";
import { ALLERGEN_OPTIONS, api, ApiError, AuthResponse, INDIAN_CITIES } from "../api";

interface Props {
  onAuthenticated: (auth: AuthResponse) => void;
}

export function AuthView({ onAuthenticated }: Props) {
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [address, setAddress] = useState("");
  const [diet, setDiet] = useState<"veg" | "nonveg" | "jain" | "eggetarian">("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [budget, setBudget] = useState("400");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function toggleAllergen(item: string) {
    setAllergens((prev) => (prev.includes(item) ? prev.filter((a) => a !== item) : [...prev, item]));
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const auth =
        mode === "login"
          ? await api.login(email.trim(), password)
          : await api.signup({
              name: name.trim(),
              email: email.trim(),
              password,
              city,
              address: address.trim(),
              diet,
              allergens,
              default_budget: budget ? Number(budget) : null,
            });
      onAuthenticated(auth);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Authentication failed.");
    } finally {
      setBusy(false);
    }
  }

  async function quickDemo(demoEmail: string) {
    setError(null);
    setBusy(true);
    try {
      const auth = await api.login(demoEmail, "demo1234");
      onAuthenticated(auth);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Demo login failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-shell">
      <section className="auth-hero" aria-label="About Twiggy Genie">
        <div className="auth-brand">
          <span className="auth-brand-mark" aria-hidden="true">
            <UtensilsCrossed size={20} />
          </span>
          <span>Twiggy Genie</span>
        </div>

        <div className="stack-md">
          <h1>Order delicious food, strictly guarded by code.</h1>
          <p>
            Chat in English or Hinglish with Genie, browse 120 restaurants and 3,000 dishes across 6 Indian cities,
            or connect any MCP-compatible AI assistant to <code>/mcp</code>.
          </p>
          <ul className="hero-points">
            <li>
              <ShieldCheck size={18} color="#fdba74" aria-hidden="true" />
              Hard allergen, diet, and closed-restaurant blocks in the service layer
            </li>
            <li>
              <Sparkles size={18} color="#fdba74" aria-hidden="true" />
              Visible MCP tool traces &amp; single-use confirmation IDs before every order
            </li>
            <li>
              <Zap size={18} color="#fdba74" aria-hidden="true" />
              Live restart-safe order tracking from Placed to Delivered
            </li>
          </ul>
        </div>

        <div className="muted" style={{ color: "rgb(255 247 237 / 0.65)", fontSize: "0.8rem" }}>
          India AI Open Round 2 · AI Engineer (Build) · Remote Streamable HTTP MCP Server
        </div>
      </section>

      <section className="auth-card-wrap">
        <div className="auth-card">
          <div className="tab-strip" role="tablist" aria-label="Authentication mode">
            <button
              type="button"
              role="tab"
              aria-selected={mode === "login"}
              className={`tab-btn ${mode === "login" ? "active" : ""}`}
              onClick={() => {
                setMode("login");
                setError(null);
              }}
            >
              Log in
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === "signup"}
              className={`tab-btn ${mode === "signup" ? "active" : ""}`}
              onClick={() => {
                setMode("signup");
                setError(null);
              }}
            >
              Sign up
            </button>
          </div>

          {error && (
            <div className="alert alert-error" role="alert">
              <AlertTriangle size={16} aria-hidden="true" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="stack-md">
            {mode === "signup" && (
              <div className="field">
                <label htmlFor="auth-name">Full name</label>
                <input
                  id="auth-name"
                  className="input"
                  type="text"
                  autoComplete="name"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Chandrashekhar Loni"
                />
              </div>
            )}

            <div className="field">
              <label htmlFor="auth-email">Email</label>
              <input
                id="auth-email"
                className="input"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
              />
            </div>

            <div className="field">
              <label htmlFor="auth-password">Password</label>
              <input
                id="auth-password"
                className="input"
                type="password"
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                required
                minLength={4}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="At least 4 characters"
              />
            </div>

            {mode === "signup" && (
              <>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.7rem" }}>
                  <div className="field">
                    <label htmlFor="auth-city">City</label>
                    <select id="auth-city" className="select" value={city} onChange={(e) => setCity(e.target.value)}>
                      {INDIAN_CITIES.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="field">
                    <label htmlFor="auth-diet">Diet</label>
                    <select
                      id="auth-diet"
                      className="select"
                      value={diet}
                      onChange={(e) => setDiet(e.target.value as typeof diet)}
                    >
                      <option value="veg">Vegetarian</option>
                      <option value="jain">Jain</option>
                      <option value="eggetarian">Eggetarian</option>
                      <option value="nonveg">Non-veg</option>
                    </select>
                  </div>
                </div>

                <div className="field">
                  <label htmlFor="auth-address">Delivery address</label>
                  <input
                    id="auth-address"
                    className="input"
                    type="text"
                    autoComplete="street-address"
                    value={address}
                    onChange={(e) => setAddress(e.target.value)}
                    placeholder="12 MG Road, Indiranagar"
                  />
                </div>

                <div className="field">
                  <label htmlFor="auth-budget">Default budget (Rs)</label>
                  <input
                    id="auth-budget"
                    className="input tabular"
                    type="number"
                    min={0}
                    step={50}
                    value={budget}
                    onChange={(e) => setBudget(e.target.value)}
                  />
                </div>

                <fieldset style={{ border: 0, padding: 0, margin: 0 }} className="field">
                  <legend style={{ fontSize: "0.85rem", fontWeight: 600, marginBottom: "0.3rem" }}>Allergens to block</legend>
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
              </>
            )}

            <button type="submit" className="btn btn-primary btn-block" disabled={busy}>
              {busy ? "Please wait..." : mode === "login" ? "Log in to Twiggy Genie" : "Create account"}
            </button>
          </form>

          <div className="demo-box">
            <span className="demo-box-title">One-click evaluator demos</span>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.5rem" }}>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => quickDemo("demo@twiggygenie.app")}
                disabled={busy}
              >
                Veg + Peanut Allergy
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => quickDemo("jain@twiggygenie.app")}
                disabled={busy}
              >
                Jain (Mumbai)
              </button>
            </div>
            <span className="muted" style={{ fontSize: "0.75rem" }}>
              Demo password: <code>demo1234</code> · Accounts: <code>demo@twiggygenie.app</code> &amp; <code>jain@twiggygenie.app</code>
            </span>
          </div>
        </div>
      </section>
    </main>
  );
}
