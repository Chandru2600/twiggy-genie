import { useCallback, useEffect, useState } from "react";
import {
  LogOut,
  MessageSquare,
  Package,
  RefreshCw,
  ShoppingBag,
  Store,
  UserCircle2,
  UtensilsCrossed,
} from "lucide-react";
import { api, AuthResponse, Cart, getStoredToken, Order, Profile, setStoredToken } from "./api";
import { AuthView } from "./components/AuthView";
import { BrowseView } from "./components/BrowseView";
import { CartPanel } from "./components/CartPanel";
import { ChatView } from "./components/ChatView";
import { OrderCard } from "./components/OrderCard";
import { ProfileView } from "./components/ProfileView";

type Tab = "chat" | "browse" | "orders" | "profile";

export default function App() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [cart, setCart] = useState<Cart | null>(null);
  const [orders, setOrders] = useState<Order[]>([]);
  const [tab, setTab] = useState<Tab>("chat");
  const [booting, setBooting] = useState(true);
  const [mobileCartOpen, setMobileCartOpen] = useState(false);
  const [cancellingId, setCancellingId] = useState<string | null>(null);

  const loadSessionData = useCallback(async () => {
    const [pf, ct, ord] = await Promise.all([api.getProfile(), api.getCart(), api.listOrders()]);
    setProfile(pf);
    setCart(ct);
    setOrders(ord.orders);
  }, []);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setBooting(false);
      return;
    }
    loadSessionData()
      .catch(() => {
        setStoredToken(null);
        setProfile(null);
      })
      .finally(() => setBooting(false));
  }, [loadSessionData]);

  // Poll orders gently while on Orders tab so the live status simulator updates smoothly.
  useEffect(() => {
    if (!profile || tab !== "orders") return;
    const id = window.setInterval(() => {
      api
        .listOrders()
        .then((res) => setOrders(res.orders))
        .catch(() => {});
    }, 5000);
    return () => window.clearInterval(id);
  }, [profile, tab]);

  async function handleAuthenticated(auth: AuthResponse) {
    setStoredToken(auth.token);
    setProfile(auth.profile);
    await loadSessionData();
    setTab("chat");
  }

  function handleLogout() {
    setStoredToken(null);
    setProfile(null);
    setCart(null);
    setOrders([]);
  }

  async function handleOrderPlaced(order: Order) {
    setOrders((prev) => [order, ...prev.filter((o) => o.id !== order.id)]);
    setTab("orders");
  }

  async function handleCancelOrder(orderId: string) {
    setCancellingId(orderId);
    try {
      const updated = await api.cancelOrder(orderId);
      setOrders((prev) => prev.map((o) => (o.id === updated.id ? updated : o)));
    } finally {
      setCancellingId(null);
    }
  }

  if (booting) {
    return (
      <main style={{ display: "grid", placeItems: "center", minBlockSize: "100dvb" }}>
        <p className="muted">Loading Twiggy Genie...</p>
      </main>
    );
  }

  if (!profile) {
    return <AuthView onAuthenticated={handleAuthenticated} />;
  }

  return (
    <div className="app-shell">
      <header className="app-header">
        <button type="button" className="brand-link" onClick={() => setTab("chat")}>
          <span className="brand-dot" aria-hidden="true">
            <UtensilsCrossed size={17} />
          </span>
          <span>Twiggy Genie</span>
        </button>

        <nav className="nav-links" aria-label="Main navigation">
          <button type="button" className={`nav-btn ${tab === "chat" ? "active" : ""}`} onClick={() => setTab("chat")}>
            <MessageSquare size={16} aria-hidden="true" />
            <span>Genie Chat</span>
          </button>
          <button type="button" className={`nav-btn ${tab === "browse" ? "active" : ""}`} onClick={() => setTab("browse")}>
            <Store size={16} aria-hidden="true" />
            <span>Restaurants</span>
          </button>
          <button type="button" className={`nav-btn ${tab === "orders" ? "active" : ""}`} onClick={() => setTab("orders")}>
            <Package size={16} aria-hidden="true" />
            <span>Orders</span>
            {orders.length > 0 && <span className="badge badge-muted tabular">{orders.length}</span>}
          </button>
          <button type="button" className={`nav-btn ${tab === "profile" ? "active" : ""}`} onClick={() => setTab("profile")}>
            <UserCircle2 size={16} aria-hidden="true" />
            <span>Profile</span>
          </button>
        </nav>

        <div className="header-right">
          <span className="badge badge-veg" title="Active diet guardrail">
            {profile.diet}
          </span>
          {profile.allergens.length > 0 && (
            <span className="badge badge-danger" title="Blocked allergens">
              no {profile.allergens.join(", ")}
            </span>
          )}
          <button
            type="button"
            className="btn btn-secondary btn-sm cart-toggle-mobile"
            onClick={() => setMobileCartOpen(true)}
            aria-label="Open cart"
          >
            <ShoppingBag size={15} aria-hidden="true" />
            <span className="tabular">{cart?.item_count || 0}</span>
          </button>
          <button type="button" className="btn btn-ghost btn-sm" onClick={handleLogout} title="Log out">
            <LogOut size={15} aria-hidden="true" />
            <span className="visually-hidden">Log out</span>
          </button>
        </div>
      </header>

      <div className="app-body">
        <main className="main-pane">
          {tab === "chat" && (
            <ChatView
              profile={profile}
              onCartChange={setCart}
              onOrderUpdate={(o) => setOrders((prev) => [o, ...prev.filter((x) => x.id !== o.id)])}
            />
          )}

          {tab === "browse" && <BrowseView profile={profile} onCartChange={setCart} />}

          {tab === "orders" && (
            <section className="stack-md">
              <div className="row-between">
                <div>
                  <h1 style={{ fontSize: "1.55rem" }}>Your Orders</h1>
                  <p className="muted">Restart-safe status simulator advances every 60s (auto-refreshes every 5s)</p>
                </div>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => api.listOrders().then((r) => setOrders(r.orders))}
                >
                  <RefreshCw size={14} aria-hidden="true" /> Refresh
                </button>
              </div>
              {orders.length === 0 ? (
                <div className="card empty-state">
                  <Package size={30} strokeWidth={1.5} aria-hidden="true" />
                  <p>No orders placed yet.</p>
                  <button type="button" className="btn btn-primary btn-sm" onClick={() => setTab("chat")}>
                    Order with Genie
                  </button>
                </div>
              ) : (
                <div className="stack-md">
                  {orders.map((ord) => (
                    <OrderCard
                      key={ord.id}
                      order={ord}
                      onCancel={handleCancelOrder}
                      cancelling={cancellingId === ord.id}
                    />
                  ))}
                </div>
              )}
            </section>
          )}

          {tab === "profile" && <ProfileView profile={profile} onUpdated={setProfile} />}
        </main>

        <CartPanel
          cart={cart}
          onCartChange={setCart}
          onOrderPlaced={handleOrderPlaced}
          mobileOpen={mobileCartOpen}
          onCloseMobile={() => setMobileCartOpen(false)}
        />
      </div>
    </div>
  );
}
