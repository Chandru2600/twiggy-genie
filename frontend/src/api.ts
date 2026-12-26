/* Typed API client for Twiggy Genie REST endpoints + SSE streaming chat */

export interface Profile {
  user_id: string;
  name: string;
  email: string;
  address: string;
  city: string;
  diet: "veg" | "nonveg" | "jain" | "eggetarian";
  allergens: string[];
  default_budget: number | null;
}

export interface AuthResponse {
  token: string;
  access_token: string;
  token_type: string;
  user_id: string;
  profile: Profile;
}

export interface Dish {
  id: string;
  dish_id: string;
  restaurant_id: string;
  restaurant_name: string;
  name: string;
  description: string;
  price: number;
  veg_type: "veg" | "egg" | "nonveg";
  is_veg: boolean;
  is_jain_friendly: boolean;
  contains_egg: boolean;
  spice_level: number;
  allergens: string[];
  prep_time_minutes: number;
  eta_minutes: number;
  rating: number;
  is_available: boolean;
  safe_for_user?: boolean;
  blocked_reasons?: string[];
}

export interface Restaurant {
  id: string;
  restaurant_id: string;
  name: string;
  city: string;
  cuisine: string;
  cuisines: string[];
  rating: number;
  area: string;
  is_open: boolean;
  open_hours: string;
  price_band: number;
  description: string;
  content_sanitized: boolean;
  distance_km: number;
  travel_minutes: number;
  eta_minutes: number;
  starting_price?: number;
  sample_dishes?: Partial<Dish>[];
}

export interface CartItem {
  id: string;
  dish_id: string;
  name: string;
  quantity: number;
  unit_price: number;
  line_total: number;
  veg_type: string;
  is_jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
}

export interface BudgetStatus {
  within_budget: boolean;
  effective_budget: number | null;
  high_value_threshold: number;
  requires_reconfirmation: boolean;
  warnings: string[];
}

export interface Cart {
  cart_id: string | null;
  restaurant_id: string | null;
  restaurant_name: string | null;
  restaurant_is_open: boolean | null;
  items: CartItem[];
  item_count: number;
  subtotal: number;
  delivery_fee: number;
  taxes: number;
  total: number;
  eta_minutes: number | null;
  budget_status: BudgetStatus;
  requires_reconfirmation: boolean;
}

export interface OrderPreview {
  confirmation_id: string;
  restaurant_name: string;
  items: CartItem[];
  subtotal: number;
  delivery_fee: number;
  taxes: number;
  total: number;
  eta_minutes: number;
  delivery_address: string;
  expires_at: string;
  requires_reconfirmation: boolean;
  reconfirmation_code?: string | null;
  budget_warnings: string[];
}

export interface OrderStage {
  stage: string;
  completed: boolean;
  active?: boolean;
  timestamp: string | null;
}

export interface Order {
  id: string;
  order_id: string;
  restaurant_id: string;
  restaurant_name: string;
  items: Array<{ dish_id: string; name: string; quantity: number; unit_price: number; line_total: number }>;
  subtotal: number;
  delivery_fee: number;
  taxes: number;
  total: number;
  status: string;
  stage_index: number;
  timeline: OrderStage[];
  placed_at: string;
  eta_minutes: number;
  remaining_eta_minutes: number;
  delivery_address: string;
  can_cancel: boolean;
}

export interface ToolCallTrace {
  tool: string;
  input: Record<string, unknown>;
  is_error: boolean;
  latency_ms: number;
  summary: string;
  result?: unknown;
}

export interface ChatResponse {
  reply: string;
  mode: string;
  tool_calls: ToolCallTrace[];
  tool_call_count: number;
  cart: Cart;
  needs_confirmation: boolean;
  confirmation_id: string | null;
  asked_clarifying_question: boolean;
  guardrail_blocked: boolean;
  preview: OrderPreview | null;
  order: Order | null;
  latency_ms: number;
}

export class ApiError extends Error {
  code: string;
  status: number;

  constructor(message: string, code = "API_ERROR", status = 400) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

const TOKEN_KEY = "twiggy_genie_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const resp = await fetch(path, { ...options, headers });
  const text = await resp.text();
  const json = text ? JSON.parse(text) : {};
  if (!resp.ok) {
    const err = json?.error;
    throw new ApiError(err?.message || `Request failed (${resp.status})`, err?.code || "HTTP_ERROR", resp.status);
  }
  return json as T;
}

export const api = {
  signup: (payload: {
    name: string;
    email: string;
    password: string;
    city: string;
    address: string;
    diet: string;
    allergens: string[];
    default_budget: number | null;
  }) => request<AuthResponse>("/api/auth/signup", { method: "POST", body: JSON.stringify(payload) }),

  login: (email: string, password: string) =>
    request<AuthResponse>("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),

  getProfile: () => request<Profile>("/api/profile"),

  updateProfile: (payload: Partial<Profile>) =>
    request<Profile>("/api/profile", { method: "PUT", body: JSON.stringify(payload) }),

  getRestaurants: (params: Record<string, string | number | boolean | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== false) qs.set(k, String(v));
    });
    return request<{ restaurants: Restaurant[]; count: number; total_matches: number }>(
      `/api/restaurants?${qs.toString()}`
    );
  },

  getMenu: (restaurantId: string, params: Record<string, string | number | boolean | undefined> = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== false) qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<{ restaurant: Restaurant; dishes: Dish[]; count: number; filtered_out_count: number }>(
      `/api/restaurants/${encodeURIComponent(restaurantId)}/menu${suffix}`
    );
  },

  getCart: () => request<Cart>("/api/cart"),

  addToCart: (dish_id: string, quantity = 1, replace_cart = false) =>
    request<Cart>("/api/cart/items", { method: "POST", body: JSON.stringify({ dish_id, quantity, replace_cart }) }),

  updateCartItem: (dish_id: string, quantity: number) =>
    request<Cart>(`/api/cart/items/${encodeURIComponent(dish_id)}`, {
      method: "PATCH",
      body: JSON.stringify({ quantity }),
    }),

  removeCartItem: (dish_id: string) =>
    request<Cart>(`/api/cart/items/${encodeURIComponent(dish_id)}`, { method: "DELETE" }),

  clearCart: () => request<Cart>("/api/cart", { method: "DELETE" }),

  previewOrder: (delivery_address?: string) =>
    request<OrderPreview>("/api/orders/preview", {
      method: "POST",
      body: JSON.stringify(delivery_address ? { delivery_address } : {}),
    }),

  placeOrder: (confirmation_id: string, confirm_high_value = false) =>
    request<Order>("/api/orders", {
      method: "POST",
      body: JSON.stringify({ confirmation_id, confirm_high_value }),
    }),

  listOrders: () => request<{ orders: Order[]; count: number }>("/api/orders"),

  getUsual: () =>
    request<{
      has_usual: boolean;
      order_id?: string;
      restaurant_name?: string;
      items?: Array<{ dish_id: string; name: string; quantity: number; unit_price: number; line_total: number }>;
      estimated_subtotal?: number;
      safe_to_reorder?: boolean;
      blocked_reasons?: string[];
      favourite_cuisine?: string | null;
      favourite_dish?: string | null;
    }>("/api/orders/usual"),

  getOrder: (orderId: string) => request<Order>(`/api/orders/${encodeURIComponent(orderId)}`),

  cancelOrder: (orderId: string) =>
    request<Order>(`/api/orders/${encodeURIComponent(orderId)}/cancel`, { method: "POST" }),

  resetChat: (session_id: string) =>
    request<{ ok: boolean }>("/api/chat/reset", { method: "POST", body: JSON.stringify({ session_id }) }),

  async streamChat(
    message: string,
    session_id: string,
    history: Array<{ role: string; content: string }>,
    onToolCall: (tc: ToolCallTrace) => void,
    onDelta: (chunk: string) => void
  ): Promise<ChatResponse> {
    const token = getStoredToken();
    const resp = await fetch("/api/chat", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ message, session_id, history, stream: true }),
    });
    if (!resp.ok || !resp.body) {
      const txt = await resp.text();
      let msg = `Chat failed (${resp.status})`;
      try {
        msg = JSON.parse(txt)?.error?.message || msg;
      } catch {
        /* ignore */
      }
      throw new ApiError(msg, "CHAT_ERROR", resp.status);
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finalPayload: ChatResponse | null = null;

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() || "";
      for (const block of blocks) {
        const lines = block.split("\n");
        let eventName = "message";
        let dataLine = "";
        for (const line of lines) {
          if (line.startsWith("event:")) eventName = line.slice(6).trim();
          if (line.startsWith("data:")) dataLine += line.slice(5).trim();
        }
        if (!dataLine) continue;
        const parsed = JSON.parse(dataLine);
        if (eventName === "tool_call") onToolCall(parsed as ToolCallTrace);
        else if (eventName === "delta") onDelta(parsed.text || "");
        else if (eventName === "done") finalPayload = parsed as ChatResponse;
      }
    }

    if (!finalPayload) {
      throw new ApiError("Stream ended unexpectedly.", "STREAM_ERROR", 500);
    }
    return finalPayload;
  },
};

export const INDIAN_CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"] as const;
export const ALLERGEN_OPTIONS = ["peanut", "dairy", "gluten", "soy", "egg", "shellfish", "tree_nut"] as const;
export const CUISINE_OPTIONS = [
  "South Indian",
  "North Indian",
  "Biryani",
  "Chinese",
  "Street Food",
  "Healthy",
  "Desserts",
  "Seafood",
] as const;
