export const API_BASE = (
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");
export const MCP_URL = (
  process.env.NEXT_PUBLIC_MCP_URL || `${API_BASE}/mcp`
).replace(/\/+$/, "");

export interface Profile {
  user_id: string;
  email: string;
  full_name: string;
  diet: "veg" | "jain" | "eggetarian" | "nonveg";
  allergens: string[];
  city: string;
  phone?: string | null;
  address: string;
  landmark?: string | null;
  postal_code?: string | null;
  lat: number | null;
  lng: number | null;
  is_demo_address: boolean;
  default_budget: number;
  spice_preference: number | null;
  favorite_restaurants: string[];
  is_eval_user: boolean;
}

export interface Restaurant {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  raw_description_flagged: boolean;
  lat: number;
  lng: number;
  rating: number;
  open_hours: string;
  is_open: boolean;
  price_band: number;
  distance_km: number | null;
  travel_minutes: number | null;
  estimated_eta_minutes: number | null;
  eta_verified: boolean;
  eta_source: string;
}

export interface Dish {
  id: string;
  restaurant_id: string;
  restaurant_name?: string;
  restaurant_is_open?: boolean;
  name: string;
  veg_type: "veg" | "egg" | "nonveg";
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[] | null;
  allergens_verified: boolean;
  price: number;
  prep_minutes: number;
  rating: number;
  is_available: boolean;
  estimated_eta_minutes: number | null;
  eta_verified: boolean;
  safety_eligible: boolean;
  safety_reasons: string[];
}

export interface CartItem {
  id: string;
  dish_id: string;
  dish_name: string;
  restaurant_id: string;
  restaurant_name: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[] | null;
  allergens_verified: boolean;
  unit_price: number;
  quantity: number;
  line_total: number;
  prep_minutes: number;
}

export interface Cart {
  items: CartItem[];
  restaurant_id: string | null;
  restaurant_name: string | null;
  restaurant_is_open: boolean | null;
  item_count: number;
  subtotal: number;
  delivery_fee: number;
  total_amount: number;
  eta_minutes: number | null;
  eta_verified: boolean;
  eta_note: string;
  diet_ok: boolean;
  allergens_ok: boolean;
  budget_ok: boolean;
  user_budget: number;
  requires_high_value_approval: boolean;
  delivery_address?: string;
  is_demo_address?: boolean;
  safety_warnings: string[];
}

export interface PreviewOrder {
  confirmation_id: string;
  cart_hash: string;
  status: string;
  expires_at: string;
  cart: Cart;
  delivery_address?: string;
  is_demo_address?: boolean;
  requires_high_value_approval: boolean;
  high_value_threshold: number;
  message: string;
}

export interface Order {
  id: string;
  restaurant_id: string;
  restaurant_name: string;
  confirmation_id: string;
  status: string;
  subtotal: number;
  delivery_fee: number;
  total_amount: number;
  eta_minutes: number | null;
  eta_verified: boolean;
  delivery_address: string;
  cancellation_reason: string | null;
  created_at: string;
  updated_at: string;
  items: { dish_id: string; dish_name: string; unit_price: number; quantity: number; line_total: number }[];
  events: { status: string; note: string; created_at: string }[];
}

export interface ToolTrace {
  tool: string;
  arguments: Record<string, unknown>;
  status: "ok" | "blocked" | "error";
  duration_ms: number;
  summary: string;
}

export interface ChatResponse {
  reply: string;
  needs_clarification: boolean;
  clarifying_question: string | null;
  requires_confirmation: boolean;
  confirmation: PreviewOrder | null;
  requires_high_value_approval: boolean;
  tool_trace: ToolTrace[];
  suggested_restaurants: Restaurant[];
  suggested_dishes: Dish[];
  cart: Cart;
  order: Order | null;
  provider: string;
}

export interface EvalRun {
  id: string;
  mode: string;
  total_intents: number;
  passed_intents: number;
  task_success_rate: number;
  metrics: Record<string, number | string>;
  results: {
    id: number;
    text: string;
    passed: boolean;
    tool_calls: number;
    latency_ms: number;
    cart_total: number;
    failure_reasons: string[];
    reply_preview: string;
  }[];
  created_at: string;
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("twiggy_token");
}

export function setToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) localStorage.setItem("twiggy_token", token);
  else localStorage.removeItem("twiggy_token");
}

function extractErrorMessage(data: Record<string, unknown>, status: number): string {
  const detail = data?.detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (item && typeof item === "object") {
          const rec = item as { loc?: unknown[]; msg?: string };
          const field = Array.isArray(rec.loc) ? rec.loc.slice(1).join(".") : "";
          return field ? `${field}: ${rec.msg || "invalid value"}` : rec.msg || "Invalid input";
        }
        return String(item);
      })
      .join("; ");
  }
  if (detail && typeof detail === "object" && "message" in detail) {
    return String((detail as { message: unknown }).message);
  }
  if (typeof detail === "string" && detail) return detail;
  if (typeof data?.message === "string" && data.message) return data.message;
  return `Request failed (${status})`;
}

function formatNetworkError(url: string, err: unknown): Error {
  const raw = err instanceof Error ? err.message : String(err);
  if (raw === "Failed to fetch" || raw === "Load failed" || raw.includes("NetworkError")) {
    return new Error(
      `Cannot reach the Twiggy Genie backend at ${url}. Verify the backend server is live and CORS_ORIGINS allows this origin (${typeof window !== "undefined" ? window.location.origin : "frontend"}).`
    );
  }
  return new Error(raw || `Network error connecting to ${url}`);
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init.headers as Record<string, string>),
  };
  if (token) headers.Authorization = `Bearer ${token}`;

  const url = `${API_BASE}${path}`;
  let res: Response;
  try {
    res = await fetch(url, { ...init, headers });
  } catch (err) {
    throw formatNetworkError(url, err);
  }
  const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
  if (!res.ok) {
    throw new Error(extractErrorMessage(data, res.status));
  }
  return data as T;
}

export const api = {
  health: () => request<{ status: string; restaurants_seeded: number; dishes_seeded: number; mcp_endpoint: string; llm_provider: string }>("/health"),
  signup: (body: Record<string, unknown>) =>
    request<{ token: string; user: Profile }>("/api/auth/signup", { method: "POST", body: JSON.stringify(body) }),
  login: (email: string, password: string) =>
    request<{ token: string; user: Profile }>("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  logout: () => request<{ ok: boolean }>("/api/auth/logout", { method: "POST" }),
  demoToken: (body: { diet: string; allergens: string[]; city: string; budget: number }) =>
    request<{ token: string }>("/api/eval/token", { method: "POST", body: JSON.stringify(body) }),
  profile: () => request<Profile>("/api/profile"),
  updateProfile: (body: Partial<Profile>) =>
    request<Profile>("/api/profile", { method: "PUT", body: JSON.stringify(body) }),
  restaurants: (params: Record<string, string | number | boolean | undefined> = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    });
    return request<Restaurant[]>(`/api/restaurants?${qs.toString()}`);
  },
  menu: (id: string, onlySafe = false) =>
    request<{ restaurant: Restaurant; dishes: Dish[]; total_dishes: number; filtered_count: number }>(
      `/api/restaurants/${id}/menu?only_safe=${onlySafe}`
    ),
  cart: () => request<Cart>("/api/cart"),
  addToCart: (dish_id: string, quantity = 1, replace = false) =>
    request<Cart>(`/api/cart/items?replace_other_restaurant=${replace}`, {
      method: "POST",
      body: JSON.stringify({ dish_id, quantity }),
    }),
  updateCartItem: (dish_id: string, quantity: number) =>
    request<Cart>(`/api/cart/items/${dish_id}`, {
      method: "PATCH",
      body: JSON.stringify({ quantity }),
    }),
  clearCart: () => request<Cart>("/api/cart", { method: "DELETE" }),
  previewOrder: () => request<PreviewOrder>("/api/orders/preview", { method: "POST" }),
  placeOrder: (confirmation_id: string, high_value_confirmed = false) =>
    request<Order>("/api/orders", {
      method: "POST",
      body: JSON.stringify({ confirmation_id, high_value_confirmed }),
    }),
  orders: () => request<Order[]>("/api/orders"),
  advanceOrder: (id: string) => request<Order>(`/api/orders/${id}/advance`, { method: "POST" }),
  cancelOrder: (id: string, reason = "Cancelled by user") =>
    request<Order>(`/api/orders/${id}/cancel`, { method: "POST", body: JSON.stringify({ reason }) }),
  chat: (body: { message: string; high_value_confirmed?: boolean; confirmation_id?: string }) =>
    request<ChatResponse>("/api/agent/chat", { method: "POST", body: JSON.stringify(body) }),
  chatStream: async (
    body: { message: string; high_value_confirmed?: boolean; confirmation_id?: string },
    handlers: {
      onTrace?: (trace: ToolTrace) => void;
      onToken?: (text: string) => void;
      onDone?: (res: ChatResponse) => void;
    }
  ): Promise<void> => {
    const token = getToken();
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    if (token) headers.Authorization = `Bearer ${token}`;

    const url = `${API_BASE}/api/agent/chat/stream`;
    let res: Response;
    try {
      res = await fetch(url, {
        method: "POST",
        headers,
        body: JSON.stringify(body),
      });
    } catch (err) {
      throw formatNetworkError(url, err);
    }
    if (!res.ok || !res.body) {
      const errData = (await res.json().catch(() => ({}))) as Record<string, unknown>;
      throw new Error(extractErrorMessage(errData, res.status));
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let currentEvent = "message";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";
      for (const rawLine of lines) {
        const line = rawLine.trimEnd();
        if (line.startsWith("event:")) {
          currentEvent = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          const payload = JSON.parse(line.slice(5).trim());
          if (currentEvent === "trace") handlers.onTrace?.(payload as ToolTrace);
          else if (currentEvent === "token") handlers.onToken?.(String(payload.text || ""));
          else if (currentEvent === "done") handlers.onDone?.(payload as ChatResponse);
        }
      }
    }
  },
  evalRuns: () => request<{ runs: EvalRun[] }>("/api/eval/runs"),
};
