import { useState } from "react";
import { AlertTriangle, CheckCircle2, ShoppingBag, Trash2, X } from "lucide-react";
import { api, ApiError, Cart, Order, OrderPreview } from "../api";

interface Props {
  cart: Cart | null;
  onCartChange: (next: Cart) => void;
  onOrderPlaced: (order: Order) => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export function CartPanel({ cart, onCartChange, onOrderPlaced, mobileOpen, onCloseMobile }: Props) {
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [highValueChecked, setHighValueChecked] = useState(false);

  async function updateQty(dishId: string, qty: number) {
    setError(null);
    setPreview(null);
    setHighValueChecked(false);
    setBusy(true);
    try {
      const updated = await api.updateCartItem(dishId, qty);
      onCartChange(updated);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not update cart.");
    } finally {
      setBusy(false);
    }
  }

  async function clearAll() {
    setError(null);
    setPreview(null);
    setHighValueChecked(false);
    setBusy(true);
    try {
      const updated = await api.clearCart();
      onCartChange(updated);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not clear cart.");
    } finally {
      setBusy(false);
    }
  }

  async function handlePreview() {
    setError(null);
    setBusy(true);
    setHighValueChecked(false);
    try {
      const data = await api.previewOrder();
      setPreview(data);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not preview order.");
    } finally {
      setBusy(false);
    }
  }

  async function handlePlace() {
    if (!preview) return;
    setError(null);
    setBusy(true);
    try {
      const order = await api.placeOrder(preview.confirmation_id, highValueChecked);
      setPreview(null);
      setHighValueChecked(false);
      onCartChange(await api.getCart());
      onOrderPlaced(order);
      onCloseMobile();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not place order.");
    } finally {
      setBusy(false);
    }
  }

  const items = cart?.items || [];

  return (
    <>
      <div className={`mobile-backdrop ${mobileOpen ? "open" : ""}`} onClick={onCloseMobile} aria-hidden="true" />
      <aside className={`cart-sidebar ${mobileOpen ? "mobile-open" : ""}`} aria-label="Live shopping cart">
        <div className="cart-header">
          <div className="row-gap">
            <ShoppingBag size={18} color="#c2410c" aria-hidden="true" />
            <h2>Live Cart</h2>
            {cart && cart.item_count > 0 && <span className="badge badge-info tabular">{cart.item_count}</span>}
          </div>
          <div className="row-gap">
            {items.length > 0 && (
              <button type="button" className="btn btn-ghost btn-sm" onClick={clearAll} disabled={busy} title="Clear cart">
                <Trash2 size={14} aria-hidden="true" /> Clear
              </button>
            )}
            <button
              type="button"
              className="btn btn-ghost btn-sm cart-toggle-mobile"
              onClick={onCloseMobile}
              aria-label="Close cart"
            >
              <X size={18} />
            </button>
          </div>
        </div>

        {error && (
          <div className="alert alert-error" role="alert">
            <AlertTriangle size={16} aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        {items.length === 0 ? (
          <div className="empty-state">
            <ShoppingBag size={30} strokeWidth={1.5} aria-hidden="true" />
            <p>Your cart is empty.</p>
            <p className="muted">Ask Genie or browse restaurants to add allergen-safe dishes.</p>
          </div>
        ) : (
          <div className="stack-md">
            <div className="row-between">
              <strong style={{ fontSize: "0.9rem" }}>{cart?.restaurant_name}</strong>
              {cart?.eta_minutes && <span className="badge badge-muted tabular">~{cart.eta_minutes} min</span>}
            </div>

            <div>
              {items.map((item) => (
                <div key={item.dish_id} className="cart-item">
                  <div className="stack-sm" style={{ gap: "0.18rem" }}>
                    <div className="row-gap">
                      <span
                        className={`badge ${
                          item.is_jain_friendly ? "badge-jain" : item.veg_type === "veg" ? "badge-veg" : item.veg_type === "egg" ? "badge-egg" : "badge-nonveg"
                        }`}
                      >
                        {item.is_jain_friendly ? "Jain" : item.veg_type}
                      </span>
                      <span style={{ fontWeight: 600, fontSize: "0.88rem" }}>{item.name}</span>
                    </div>
                    <span className="muted tabular">Rs {item.unit_price.toFixed(0)} each · Line Rs {item.line_total.toFixed(0)}</span>
                  </div>
                  <div className="qty-control" aria-label={`Quantity for ${item.name}`}>
                    <button type="button" onClick={() => updateQty(item.dish_id, item.quantity - 1)} disabled={busy} aria-label={`Decrease quantity of ${item.name}`}>
                      -
                    </button>
                    <span className="tabular">{item.quantity}</span>
                    <button type="button" onClick={() => updateQty(item.dish_id, item.quantity + 1)} disabled={busy} aria-label={`Increase quantity of ${item.name}`}>
                      +
                    </button>
                  </div>
                </div>
              ))}
            </div>

            <div className="price-rows tabular" aria-live="polite">
              <div className="price-row">
                <span>Subtotal</span>
                <span>Rs {cart!.subtotal.toFixed(2)}</span>
              </div>
              <div className="price-row">
                <span>Delivery fee</span>
                <span>Rs {cart!.delivery_fee.toFixed(2)}</span>
              </div>
              <div className="price-row">
                <span>Taxes (5%)</span>
                <span>Rs {cart!.taxes.toFixed(2)}</span>
              </div>
              <div className="price-row total">
                <span>Total</span>
                <span>Rs {cart!.total.toFixed(2)}</span>
              </div>
            </div>

            {cart?.budget_status?.warnings.map((w, i) => (
              <div key={i} className="alert alert-warn" role="status">
                <AlertTriangle size={15} aria-hidden="true" />
                <span>{w}</span>
              </div>
            ))}

            {!preview ? (
              <button type="button" className="btn btn-primary btn-block" onClick={handlePreview} disabled={busy}>
                {busy ? "Checking guardrails..." : "Preview Order & Confirm"}
              </button>
            ) : (
              <div className="card stack-sm" style={{ background: "var(--surface-muted)", padding: "0.85rem" }}>
                <div className="row-gap">
                  <CheckCircle2 size={16} color="#15803d" aria-hidden="true" />
                  <strong style={{ fontSize: "0.88rem" }}>Ready to place</strong>
                </div>
                <span className="muted" style={{ fontSize: "0.78rem" }}>
                  Confirmation ID: <code>{preview.confirmation_id}</code> (5 min expiry)
                </span>
                <span className="muted" style={{ fontSize: "0.78rem" }}>
                  Deliver to: {preview.delivery_address}
                </span>
                {preview.requires_reconfirmation && (
                  <label className="row-gap" style={{ fontSize: "0.82rem", cursor: "pointer", alignItems: "flex-start" }}>
                    <input
                      type="checkbox"
                      checked={highValueChecked}
                      onChange={(e) => setHighValueChecked(e.target.checked)}
                      style={{ marginTop: "0.2rem" }}
                    />
                    <span>
                      I explicitly re-confirm this high-value order of <strong>Rs {preview.total.toFixed(2)}</strong> (&gt; Rs 2,000).
                    </span>
                  </label>
                )}
                <div className="row-gap" style={{ justifyContent: "flex-end" }}>
                  <button type="button" className="btn btn-secondary btn-sm" onClick={() => setPreview(null)} disabled={busy}>
                    Edit
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={handlePlace}
                    disabled={busy || (preview.requires_reconfirmation && !highValueChecked)}
                  >
                    {busy ? "Placing..." : "Place Order"}
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </aside>
    </>
  );
}
