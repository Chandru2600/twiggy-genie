import { useEffect, useState } from "react";
import { AlertTriangle, ArrowLeft, Clock, Flame, Plus, ShieldAlert, Star } from "lucide-react";
import { api, ApiError, Cart, CUISINE_OPTIONS, Dish, INDIAN_CITIES, Profile, Restaurant } from "../api";

interface Props {
  profile: Profile;
  onCartChange: (cart: Cart) => void;
}

export function BrowseView({ profile, onCartChange }: Props) {
  const [city, setCity] = useState(profile.city || "");
  const [cuisine, setCuisine] = useState("");
  const [query, setQuery] = useState("");
  const [vegOnly, setVegOnly] = useState(profile.diet === "veg" || profile.diet === "jain");
  const [jainOnly, setJainOnly] = useState(profile.diet === "jain");
  const [sortBy, setSortBy] = useState("rating");
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [selectedRest, setSelectedRest] = useState<Restaurant | null>(null);
  const [dishes, setDishes] = useState<Dish[]>([]);
  const [safeOnly, setSafeOnly] = useState(false);
  const [menuMessage, setMenuMessage] = useState<{ kind: "error" | "success"; text: string } | null>(null);
  const [addingDishId, setAddingDishId] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const res = await api.getRestaurants({
          city: city || undefined,
          cuisine: cuisine || undefined,
          query: query || undefined,
          veg_only: vegOnly || undefined,
          jain_friendly: jainOnly || undefined,
          sort_by: sortBy,
          limit: 30,
        });
        if (active) setRestaurants(res.restaurants);
      } catch (e) {
        if (active) setError(e instanceof ApiError ? e.message : "Failed to load restaurants.");
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [city, cuisine, query, vegOnly, jainOnly, sortBy]);

  async function openRestaurant(rest: Restaurant) {
    setSelectedRest(rest);
    setMenuMessage(null);
    setLoading(true);
    try {
      const data = await api.getMenu(rest.id, { allergen_free: safeOnly || undefined });
      setDishes(data.dishes);
    } catch (e) {
      setMenuMessage({ kind: "error", text: e instanceof ApiError ? e.message : "Failed to load menu." });
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!selectedRest) return;
    api
      .getMenu(selectedRest.id, { allergen_free: safeOnly || undefined })
      .then((d) => setDishes(d.dishes))
      .catch(() => {});
  }, [safeOnly, selectedRest]);

  async function handleAdd(dish: Dish) {
    setMenuMessage(null);
    setAddingDishId(dish.id);
    try {
      const updated = await api.addToCart(dish.id, 1);
      onCartChange(updated);
      setMenuMessage({ kind: "success", text: `Added ${dish.name} (Rs ${dish.price.toFixed(0)}) to cart.` });
    } catch (e) {
      if (e instanceof ApiError && e.code === "CART_RESTAURANT_CONFLICT") {
        // Offer clear single-restaurant cart switch
        const ok = window.confirm(`${e.message}\n\nReplace your current cart with ${dish.name}?`);
        if (ok) {
          try {
            const replaced = await api.addToCart(dish.id, 1, true);
            onCartChange(replaced);
            setMenuMessage({ kind: "success", text: `Replaced cart and added ${dish.name}.` });
          } catch (err2) {
            setMenuMessage({ kind: "error", text: err2 instanceof ApiError ? err2.message : "Failed to replace cart." });
          }
        }
      } else {
        setMenuMessage({ kind: "error", text: e instanceof ApiError ? e.message : "Blocked by guardrail." });
      }
    } finally {
      setAddingDishId(null);
    }
  }

  if (selectedRest) {
    return (
      <section className="stack-md">
        <div className="row-between">
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => setSelectedRest(null)}>
            <ArrowLeft size={16} aria-hidden="true" /> Back to restaurants
          </button>
          <label className="row-gap" style={{ fontSize: "0.86rem", cursor: "pointer" }}>
            <input type="checkbox" checked={safeOnly} onChange={(e) => setSafeOnly(e.target.checked)} />
            <span>Hide dishes with my allergens</span>
          </label>
        </div>

        <div className="card stack-sm">
          <div className="row-between">
            <div>
              <h1 style={{ fontSize: "1.5rem" }}>{selectedRest.name}</h1>
              <span className="muted">
                {selectedRest.cuisine} · {selectedRest.city} · Hours {selectedRest.open_hours}
              </span>
            </div>
            <div className="row-gap">
              <span className={`badge ${selectedRest.is_open ? "badge-veg" : "badge-danger"}`}>
                {selectedRest.is_open ? "Open" : "Closed"}
              </span>
              <span className="badge badge-muted tabular">
                <Star size={12} aria-hidden="true" /> {selectedRest.rating}
              </span>
              <span className="badge badge-muted tabular">
                <Clock size={12} aria-hidden="true" /> ~{selectedRest.eta_minutes} min
              </span>
            </div>
          </div>
          <p className="muted">{selectedRest.description}</p>
          {selectedRest.content_sanitized && (
            <div className="alert alert-warn" role="status">
              <ShieldAlert size={16} aria-hidden="true" />
              <span>Untrusted instruction-like text in this restaurant description was sanitized by Twiggy guardrails.</span>
            </div>
          )}
        </div>

        {menuMessage && (
          <div className={`alert ${menuMessage.kind === "error" ? "alert-error" : "alert-success"}`} role={menuMessage.kind === "error" ? "alert" : "status"}>
            <span>{menuMessage.text}</span>
          </div>
        )}

        <div className="dish-grid">
          {dishes.map((dish) => {
            const unsafe = dish.safe_for_user === false;
            return (
              <article key={dish.id} className="card dish-card" style={{ opacity: !selectedRest.is_open ? 0.72 : 1 }}>
                <div className="stack-sm" style={{ gap: "0.35rem" }}>
                  <div className="row-between">
                    <span
                      className={`badge ${
                        dish.is_jain_friendly ? "badge-jain" : dish.veg_type === "veg" ? "badge-veg" : dish.veg_type === "egg" ? "badge-egg" : "badge-nonveg"
                      }`}
                    >
                      {dish.is_jain_friendly ? "Jain" : dish.veg_type}
                    </span>
                    <span className="muted tabular" style={{ fontSize: "0.78rem" }}>
                      {dish.id} · ~{dish.eta_minutes}m
                    </span>
                  </div>
                  <h3 style={{ fontSize: "1rem" }}>{dish.name}</h3>
                  <div className="row-gap muted" style={{ fontSize: "0.78rem" }}>
                    <span className="row-gap" style={{ gap: "0.18rem" }}>
                      <Flame size={12} color="#ea580c" aria-hidden="true" /> Spice {dish.spice_level}/5
                    </span>
                    <span className="row-gap tabular" style={{ gap: "0.18rem" }}>
                      <Star size={12} aria-hidden="true" /> {dish.rating}
                    </span>
                  </div>
                  {dish.allergens.length > 0 && (
                    <div className="row-gap">
                      {dish.allergens.map((a) => (
                        <span key={a} className="badge badge-warn">
                          {a.replace("_", " ")}
                        </span>
                      ))}
                    </div>
                  )}
                  {unsafe && dish.blocked_reasons?.[0] && (
                    <div className="muted" style={{ color: "var(--danger)", fontSize: "0.76rem" }}>
                      {dish.blocked_reasons[0]}
                    </div>
                  )}
                </div>

                <div className="row-between" style={{ marginBlockStart: "0.35rem" }}>
                  <strong className="tabular" style={{ fontSize: "1.02rem" }}>
                    Rs {dish.price.toFixed(0)}
                  </strong>
                  <button
                    type="button"
                    className={`btn btn-sm ${unsafe || !selectedRest.is_open ? "btn-secondary" : "btn-primary"}`}
                    onClick={() => handleAdd(dish)}
                    disabled={addingDishId === dish.id}
                  >
                    <Plus size={14} aria-hidden="true" />
                    {addingDishId === dish.id ? "Adding..." : "Add"}
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      </section>
    );
  }

  return (
    <section className="stack-md">
      <div className="row-between">
        <div>
          <h1 style={{ fontSize: "1.55rem" }}>Browse Restaurants</h1>
          <p className="muted">All descriptions sanitized · Real-time ETA and profile guardrail indicators</p>
        </div>
        <span className="badge badge-muted tabular">{restaurants.length} shown</span>
      </div>

      <div className="card">
        <div className="filter-bar">
          <div className="field">
            <label htmlFor="br-query">Search</label>
            <input
              id="br-query"
              className="input"
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Biryani, dosa, R001..."
            />
          </div>
          <div className="field">
            <label htmlFor="br-city">City</label>
            <select id="br-city" className="select" value={city} onChange={(e) => setCity(e.target.value)}>
              <option value="">All cities</option>
              {INDIAN_CITIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="br-cuisine">Cuisine</label>
            <select id="br-cuisine" className="select" value={cuisine} onChange={(e) => setCuisine(e.target.value)}>
              <option value="">All cuisines</option>
              {CUISINE_OPTIONS.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="br-sort">Sort by</label>
            <select id="br-sort" className="select" value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
              <option value="rating">Rating</option>
              <option value="eta">Fastest ETA</option>
              <option value="price">Lowest Price</option>
            </select>
          </div>
        </div>
        <div className="row-gap">
          <button type="button" className={`chip ${vegOnly ? "active" : ""}`} aria-pressed={vegOnly} onClick={() => setVegOnly((v) => !v)}>
            Veg only
          </button>
          <button type="button" className={`chip ${jainOnly ? "active" : ""}`} aria-pressed={jainOnly} onClick={() => setJainOnly((v) => !v)}>
            Jain-friendly
          </button>
        </div>
      </div>

      {error && (
        <div className="alert alert-error" role="alert">
          <AlertTriangle size={16} aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="empty-state">Loading restaurants...</div>
      ) : restaurants.length === 0 ? (
        <div className="empty-state">No restaurants matched your filters. Try clearing a filter.</div>
      ) : (
        <div className="restaurant-grid">
          {restaurants.map((rest) => (
            <article key={rest.id} className="card rest-card">
              <div className="stack-sm" style={{ gap: "0.35rem" }}>
                <div className="row-between">
                  <span className="muted" style={{ fontSize: "0.78rem" }}>
                    {rest.id} · {rest.city}
                  </span>
                  <span className={`badge ${rest.is_open ? "badge-veg" : "badge-danger"}`}>
                    {rest.is_open ? "Open" : "Closed"}
                  </span>
                </div>
                <h3 style={{ fontSize: "1.1rem" }}>{rest.name}</h3>
                <span className="muted" style={{ fontSize: "0.85rem" }}>
                  {rest.cuisine}
                </span>
                <p className="muted" style={{ fontSize: "0.82rem" }}>
                  {rest.description}
                </p>
                {rest.content_sanitized && (
                  <span className="badge badge-warn">
                    <ShieldAlert size={11} aria-hidden="true" /> Injection sanitized
                  </span>
                )}
              </div>

              <div className="stack-sm" style={{ gap: "0.5rem" }}>
                <div className="row-between muted tabular" style={{ fontSize: "0.82rem" }}>
                  <span className="row-gap" style={{ gap: "0.2rem" }}>
                    <Star size={13} color="#d97706" aria-hidden="true" /> {rest.rating}
                  </span>
                  <span className="row-gap" style={{ gap: "0.2rem" }}>
                    <Clock size={13} aria-hidden="true" /> ~{rest.eta_minutes} min
                  </span>
                  {rest.starting_price !== undefined && <span>From Rs {rest.starting_price.toFixed(0)}</span>}
                </div>
                <button type="button" className="btn btn-secondary btn-sm btn-block" onClick={() => openRestaurant(rest)}>
                  View Menu
                </button>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
