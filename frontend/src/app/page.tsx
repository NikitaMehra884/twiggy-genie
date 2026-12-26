"use client";

import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Bot,
  CheckCircle2,
  ChevronRight,
  Clock,
  Compass,
  Copy,
  Flame,
  LogOut,
  MapPin,
  Package,
  Search,
  Send,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Star,
  Terminal,
  User as UserIcon,
  UtensilsCrossed,
} from "lucide-react";
import {
  api,
  Cart,
  Dish,
  EvalRun,
  getToken,
  MCP_URL,
  Order,
  PreviewOrder,
  Profile,
  Restaurant,
  setToken,
  ToolTrace,
} from "@/lib/api";
import { CartPanel } from "@/components/CartPanel";
import { AuthModal } from "@/components/AuthModal";

type Tab = "chat" | "discover" | "orders" | "profile" | "mcp" | "eval";

interface ChatTurn {
  id: string;
  role: "user" | "assistant";
  content: string;
  traces?: ToolTrace[];
  dishes?: Dish[];
  needsClarification?: boolean;
}

const SAMPLE_PROMPTS = [
  "Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I'm vegetarian",
  "Get me a light Jain lunch",
  "I want Chinese food but I'm allergic to soy",
  "Order 10 paneer biryanis for the office",
  "Make it two",
  "Swap the paneer for something less spicy",
];

const CITIES = ["All", "Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const ALLERGENS = ["peanut", "dairy", "gluten", "soy", "tree_nut", "egg", "shellfish"];

function renderFormattedText(text: string): React.ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-white">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code key={idx} className="rounded bg-navy-900 px-1 py-0.5 font-mono text-[12px] text-brand-300">
          {part.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

export default function HomePage() {
  const [tab, setTab] = useState<Tab>("chat");
  const [profile, setProfile] = useState<Profile | null>(null);
  const [authOpen, setAuthOpen] = useState(false);
  const [toast, setToast] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  // Commerce & Cart state
  const [cart, setCart] = useState<Cart | null>(null);
  const [preview, setPreview] = useState<PreviewOrder | null>(null);
  const [highValueChecked, setHighValueChecked] = useState(false);
  const [busy, setBusy] = useState(false);

  // Chat state
  const [messages, setMessages] = useState<ChatTurn[]>([
    {
      id: "welcome",
      role: "assistant",
      content:
        "Hi! I'm **Twiggy Genie**. Tell me what you're craving — I enforce your dietary & allergen profile deterministically, show every MCP tool call, and always ask before placing an order.",
    },
  ]);
  const [chatInput, setChatInput] = useState("");
  const [chatSending, setChatSending] = useState(false);

  // Discovery state
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [selectedRest, setSelectedRest] = useState<Restaurant | null>(null);
  const [menuDishes, setMenuDishes] = useState<Dish[]>([]);
  const [cityFilter, setCityFilter] = useState("All");
  const [cuisineFilter, setCuisineFilter] = useState("");
  const [onlyOpenFilter, setOnlyOpenFilter] = useState(true);
  const [onlySafeMenu, setOnlySafeMenu] = useState(false);

  // Orders & Eval state
  const [orders, setOrders] = useState<Order[]>([]);
  const [evalRuns, setEvalRuns] = useState<EvalRun[]>([]);
  const [health, setHealth] = useState<{ restaurants_seeded: number; dishes_seeded: number } | null>(null);

  // Profile form state
  const [profName, setProfName] = useState("");
  const [profPhone, setProfPhone] = useState("");
  const [profAddress, setProfAddress] = useState("");
  const [profLandmark, setProfLandmark] = useState("");
  const [profPostal, setProfPostal] = useState("");
  const [profDiet, setProfDiet] = useState<Profile["diet"]>("veg");
  const [profCity, setProfCity] = useState("Bengaluru");
  const [profBudget, setProfBudget] = useState(500);
  const [profAllergens, setProfAllergens] = useState<string[]>([]);

  const showToast = (type: "ok" | "err", text: string) => {
    setToast({ type, text });
    setTimeout(() => setToast(null), 4500);
  };

  const refreshAuthedState = async () => {
    if (!getToken()) return;
    try {
      const [p, c, o] = await Promise.all([api.profile(), api.cart(), api.orders()]);
      setProfile(p);
      setProfName(p.full_name);
      setProfPhone(p.phone || "");
      setProfAddress(p.address || "");
      setProfLandmark(p.landmark || "");
      setProfPostal(p.postal_code || "");
      setProfDiet(p.diet);
      setProfCity(p.city);
      setProfBudget(p.default_budget);
      setProfAllergens(p.allergens);
      setCart(c);
      setOrders(o);
    } catch {
      setToken(null);
      setProfile(null);
    }
  };

  const loadRestaurants = async (cityVal = cityFilter, cuisineVal = cuisineFilter, openVal = onlyOpenFilter) => {
    try {
      const list = await api.restaurants({
        city: cityVal === "All" ? "all" : cityVal,
        cuisine: cuisineVal || undefined,
        only_open: openVal,
        limit: 40,
      });
      setRestaurants(list);
    } catch (err) {
      showToast("err", err instanceof Error ? err.message : "Failed to load restaurants");
    }
  };

  const loadMenu = async (restId: string, safeOnly = onlySafeMenu) => {
    try {
      const res = await api.menu(restId, safeOnly);
      setSelectedRest(res.restaurant);
      setMenuDishes(res.dishes);
    } catch (err) {
      showToast("err", err instanceof Error ? err.message : "Failed to load menu");
    }
  };

  const loadEvals = async () => {
    try {
      const res = await api.evalRuns();
      setEvalRuns(res.runs);
    } catch {
      // ignore if empty
    }
  };

  useEffect(() => {
    api.health().then(setHealth).catch(() => {});
    loadRestaurants("All", "", true);
    loadEvals();
    if (getToken()) {
      refreshAuthedState();
    }
  }, []);

  const ensureAuth = (): boolean => {
    if (!profile) {
      setAuthOpen(true);
      return false;
    }
    return true;
  };

  const handleSendChat = async (textOverride?: string) => {
    const msg = (textOverride ?? chatInput).trim();
    if (!msg || chatSending) return;
    if (!ensureAuth()) return;

    const assistantId = `a-${Date.now()}`;
    setChatInput("");
    setMessages((prev) => [
      ...prev,
      { id: `u-${Date.now()}`, role: "user", content: msg },
      { id: assistantId, role: "assistant", content: "", traces: [] },
    ]);
    setChatSending(true);
    try {
      await api.chatStream(
        {
          message: msg,
          high_value_confirmed: highValueChecked,
          confirmation_id: preview?.confirmation_id,
        },
        {
          onTrace: (tr) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId ? { ...m, traces: [...(m.traces || []), tr] } : m
              )
            );
          },
          onToken: (tok) => {
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantId ? { ...m, content: m.content + tok } : m))
            );
          },
          onDone: async (res) => {
            setCart(res.cart);
            if (res.confirmation) {
              setPreview(res.confirmation);
              setHighValueChecked(false);
            }
            if (res.order) {
              setPreview(null);
              const updatedOrders = await api.orders();
              setOrders(updatedOrders);
            }
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId
                  ? {
                      ...m,
                      content: res.reply,
                      traces: res.tool_trace,
                      dishes: res.suggested_dishes,
                      needsClarification: res.needs_clarification,
                    }
                  : m
              )
            );
          },
        }
      );
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.id !== assistantId));
      showToast("err", err instanceof Error ? err.message : "Genie request failed");
    } finally {
      setChatSending(false);
    }
  };

  const handleAddToCart = async (dishId: string) => {
    if (!ensureAuth()) return;
    setBusy(true);
    try {
      const updated = await api.addToCart(dishId, 1, false);
      setCart(updated);
      setPreview(null);
      showToast("ok", "Added dish to cart.");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not add dish";
      showToast("err", msg);
    } finally {
      setBusy(false);
    }
  };

  const handleUpdateQty = async (dishId: string, qty: number) => {
    if (!ensureAuth()) return;
    setBusy(true);
    try {
      const updated = await api.updateCartItem(dishId, qty);
      setCart(updated);
      setPreview(null);
    } catch (err) {
      showToast("err", err instanceof Error ? err.message : "Failed to update cart");
    } finally {
      setBusy(false);
    }
  };

  const handleClearCart = async () => {
    if (!ensureAuth()) return;
    setBusy(true);
    try {
      const updated = await api.clearCart();
      setCart(updated);
      setPreview(null);
    } finally {
      setBusy(false);
    }
  };

  const handlePreviewOrder = async () => {
    if (!ensureAuth()) return;
    setBusy(true);
    try {
      const prev = await api.previewOrder();
      setPreview(prev);
      setHighValueChecked(false);
      showToast("ok", `Preview ready (${prev.confirmation_id})`);
    } catch (err) {
      showToast("err", err instanceof Error ? err.message : "Preview failed");
    } finally {
      setBusy(false);
    }
  };

  const handlePlaceOrder = async (confirmationId: string, hvConfirmed: boolean) => {
    if (!ensureAuth()) return;
    setBusy(true);
    try {
      const order = await api.placeOrder(confirmationId, hvConfirmed);
      setPreview(null);
      setHighValueChecked(false);
      const [c, o] = await Promise.all([api.cart(), api.orders()]);
      setCart(c);
      setOrders(o);
      showToast("ok", `Order ${order.id} placed!`);
      setTab("orders");
    } catch (err) {
      showToast("err", err instanceof Error ? err.message : "Place order failed");
    } finally {
      setBusy(false);
    }
  };

  const handleAdvanceOrder = async (orderId: string) => {
    setBusy(true);
    try {
      await api.advanceOrder(orderId);
      setOrders(await api.orders());
    } catch (err) {
      showToast("err", err instanceof Error ? err.message : "Advance failed");
    } finally {
      setBusy(false);
    }
  };

  const handleCancelOrder = async (orderId: string) => {
    setBusy(true);
    try {
      await api.cancelOrder(orderId, "Cancelled from web app");
      setOrders(await api.orders());
      showToast("ok", `Order ${orderId} cancelled.`);
    } catch (err) {
      showToast("err", err instanceof Error ? err.message : "Cancel failed");
    } finally {
      setBusy(false);
    }
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ensureAuth()) return;
    setBusy(true);
    try {
      const updated = await api.updateProfile({
        full_name: profName.trim() || undefined,
        phone: profPhone.trim(),
        address: profAddress.trim(),
        landmark: profLandmark.trim(),
        postal_code: profPostal.trim(),
        diet: profDiet,
        city: profCity,
        default_budget: profBudget,
        allergens: profAllergens,
      });
      setProfile(updated);
      setPreview(null);
      setCart(await api.cart());
      showToast("ok", "Safety & delivery profile updated. Please re-preview if you had an open confirmation.");
    } catch (err) {
      showToast("err", err instanceof Error ? err.message : "Update failed");
    } finally {
      setBusy(false);
    }
  };

  const handleLogout = async () => {
    try {
      await api.logout();
    } catch {
      // ignore
    }
    setToken(null);
    setProfile(null);
    setCart(null);
    setPreview(null);
    setOrders([]);
  };

  return (
    <div className="min-h-screen bg-navy-950 text-slate-100">
      {/* Top Navbar */}
      <header className="sticky top-0 z-40 border-b border-navy-800/80 bg-navy-950/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-brand-400 to-brand-600 shadow-lg shadow-brand-500/25">
              <Sparkles className="h-5 w-5 text-white" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="whitespace-nowrap text-base font-bold tracking-tight text-white">Twiggy Genie</span>
                <span className="hidden shrink-0 whitespace-nowrap rounded-full border border-brand-500/40 bg-brand-500/15 px-2 py-0.5 text-[10px] font-semibold text-brand-400 lg:inline-flex">
                  MCP + Safety Engine
                </span>
              </div>
              <p className="text-[11px] text-slate-400">
                {health
                  ? `${health.restaurants_seeded} Restaurants · ${health.dishes_seeded.toLocaleString()} Dishes`
                  : "Connecting to Twiggy Commerce API..."}
              </p>
            </div>
          </div>

          <nav className="hidden items-center gap-1 md:flex">
            {[
              { id: "chat", label: "Genie AI", icon: Bot },
              { id: "discover", label: "Restaurants", icon: Compass },
              { id: "orders", label: "Orders", icon: Package },
              { id: "profile", label: "Safety Profile", icon: UserIcon },
              { id: "mcp", label: "MCP Setup", icon: Terminal },
              { id: "eval", label: "Evaluations", icon: Activity },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  onClick={() => setTab(item.id as Tab)}
                  className={`flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-xl px-2.5 py-2 text-xs font-medium transition lg:px-3 ${
                    tab === item.id
                      ? "bg-brand-500 text-white shadow-md shadow-brand-500/20"
                      : "text-slate-300 hover:bg-navy-800 hover:text-white"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {item.label}
                </button>
              );
            })}
          </nav>

          <div className="flex items-center gap-2">
            {profile ? (
              <div className="flex items-center gap-2">
                <div className="hidden text-right sm:block">
                  <p className="text-xs font-semibold text-white">{profile.full_name}</p>
                  <p className="text-[10px] text-slate-400">
                    {profile.diet.toUpperCase()} · {profile.city}
                    {profile.allergens.length > 0 ? ` · No ${profile.allergens.join(", ")}` : ""}
                  </p>
                </div>
                <button
                  onClick={handleLogout}
                  className="rounded-xl border border-navy-700 bg-navy-900 p-2 text-slate-300 hover:border-rose-500/50 hover:text-rose-400"
                  title="Logout"
                >
                  <LogOut className="h-4 w-4" />
                </button>
              </div>
            ) : (
              <button
                onClick={() => setAuthOpen(true)}
                className="rounded-xl bg-brand-500 px-4 py-2 text-xs font-semibold text-white shadow-lg shadow-brand-500/25 transition hover:bg-brand-600"
              >
                Sign In / Launch Demo
              </button>
            )}
          </div>
        </div>

        {/* Mobile Nav */}
        <div className="flex gap-1 overflow-x-auto border-t border-navy-800/60 px-4 py-2 md:hidden">
          {(["chat", "discover", "orders", "profile", "mcp", "eval"] as Tab[]).map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`shrink-0 rounded-lg px-3 py-1.5 text-xs font-medium capitalize ${
                tab === t ? "bg-brand-500 text-white" : "bg-navy-900 text-slate-400"
              }`}
            >
              {t}
            </button>
          ))}
        </div>
      </header>

      {/* Toast */}
      {toast && (
        <div className="fixed bottom-5 right-5 z-50 flex items-center gap-2 rounded-xl border border-navy-700 bg-navy-900 px-4 py-3 text-xs font-medium shadow-2xl">
          {toast.type === "ok" ? (
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
          ) : (
            <AlertTriangle className="h-4 w-4 text-rose-400" />
          )}
          <span>{toast.text}</span>
        </div>
      )}

      {/* Main Content */}
      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        {/* Hero Banner when not logged in */}
        {!profile && (
          <div className="mb-6 flex flex-col items-start justify-between gap-4 rounded-2xl border border-brand-500/30 bg-gradient-to-r from-navy-900 via-navy-900 to-brand-500/10 p-6 sm:flex-row sm:items-center">
            <div>
              <h1 className="text-xl font-bold text-white sm:text-2xl">
                Order safely with Genie — deterministic allergen, Jain & budget protection.
              </h1>
              <p className="mt-1 text-sm text-slate-300">
                Start an isolated demo user in one click or sign up to test multi-turn ordering, MCP tools, and live order tracking.
              </p>
            </div>
            <button
              onClick={() => setAuthOpen(true)}
              className="shrink-0 rounded-xl bg-brand-500 px-5 py-2.5 text-sm font-semibold text-white shadow-lg shadow-brand-500/30 hover:bg-brand-600"
            >
              Start Demo Session
            </button>
          </div>
        )}

        {/* TAB 1: GENIE AI CHAT (2-column layout) */}
        {tab === "chat" && (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="flex flex-col rounded-2xl border border-navy-800 bg-navy-900/70 p-4 sm:p-5 lg:col-span-8">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-navy-800 pb-3">
                <div className="flex items-center gap-2">
                  <Bot className="h-5 w-5 text-brand-400" />
                  <h2 className="text-sm font-semibold text-white">Genie AI Ordering Assistant</h2>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {SAMPLE_PROMPTS.slice(0, 3).map((p, i) => (
                    <button
                      key={i}
                      onClick={() => handleSendChat(p)}
                      className="rounded-lg border border-navy-700 bg-navy-950 px-2.5 py-1 text-[11px] text-slate-300 transition hover:border-brand-500/60 hover:text-white"
                    >
                      {p.length > 36 ? p.slice(0, 36) + "…" : p}
                    </button>
                  ))}
                </div>
              </div>

              {/* Messages */}
              <div className="flex-1 space-y-4 overflow-y-auto pr-1" style={{ minHeight: "420px", maxHeight: "540px" }}>
                {messages.map((m) => (
                  <div key={m.id} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
                    <div
                      className={`max-w-[88%] rounded-2xl px-4 py-3 text-sm ${
                        m.role === "user"
                          ? "bg-brand-500 text-white"
                          : "border border-navy-800 bg-navy-950/80 text-slate-200"
                      }`}
                    >
                      <p className="whitespace-pre-wrap leading-relaxed">{renderFormattedText(m.content)}</p>

                      {/* Tool Execution Trace */}
                      {m.traces && m.traces.length > 0 && (
                        <div className="mt-3 space-y-1.5 border-t border-navy-800 pt-2.5">
                          <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                            MCP Tool Trace ({m.traces.length})
                          </p>
                          {m.traces.map((tr, idx) => (
                            <div
                              key={idx}
                              className="flex items-center justify-between gap-2 rounded-lg border border-navy-800 bg-navy-900/90 px-2.5 py-1.5 text-[11px]"
                            >
                              <div className="flex items-center gap-2 truncate">
                                <span
                                  className={`h-2 w-2 shrink-0 rounded-full ${
                                    tr.status === "ok"
                                      ? "bg-emerald-400"
                                      : tr.status === "blocked"
                                      ? "bg-amber-400"
                                      : "bg-rose-500"
                                  }`}
                                />
                                <code className="font-semibold text-brand-400">{tr.tool}</code>
                                <span className="truncate text-slate-300">{tr.summary}</span>
                              </div>
                              <span className="shrink-0 text-[10px] text-slate-500">{tr.duration_ms}ms</span>
                            </div>
                          ))}
                        </div>
                      )}

                      {/* Suggested Dishes */}
                      {m.dishes && m.dishes.length > 0 && (
                        <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
                          {m.dishes.slice(0, 4).map((d) => (
                            <div
                              key={d.id}
                              className="flex items-center justify-between rounded-xl border border-navy-800 bg-navy-900 p-2.5 text-xs"
                            >
                              <div className="min-w-0 pr-2">
                                <p className="truncate font-semibold text-white">{d.name}</p>
                                <p className="text-[11px] text-slate-400">
                                  {d.restaurant_name} · ₹{d.price.toFixed(0)} · Spice {d.spice_level}/5
                                </p>
                              </div>
                              <button
                                onClick={() => handleAddToCart(d.id)}
                                disabled={!d.safety_eligible || busy}
                                className="shrink-0 rounded-lg bg-brand-500/20 px-2.5 py-1 text-[11px] font-semibold text-brand-400 hover:bg-brand-500 hover:text-white disabled:opacity-40"
                              >
                                + Add
                              </button>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                ))}
                {chatSending && (
                  <div className="flex justify-start">
                    <div className="rounded-2xl border border-navy-800 bg-navy-950 px-4 py-3 text-xs text-slate-400">
                      Genie is checking restaurants, safety constraints, and menus...
                    </div>
                  </div>
                )}
              </div>

              {/* Quick followups */}
              <div className="mt-3 flex flex-wrap gap-1.5 border-t border-navy-800 pt-3">
                {SAMPLE_PROMPTS.slice(3).map((p, i) => (
                  <button
                    key={i}
                    onClick={() => handleSendChat(p)}
                    className="rounded-lg border border-navy-800 bg-navy-950 px-2.5 py-1 text-[11px] text-slate-400 hover:border-brand-500/50 hover:text-white"
                  >
                    {p}
                  </button>
                ))}
              </div>

              {/* Input */}
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  handleSendChat();
                }}
                className="mt-3 flex gap-2"
              >
                <input
                  value={chatInput}
                  onChange={(e) => setChatInput(e.target.value)}
                  placeholder="Ask Genie: e.g., 'Order something spicy under ₹300, no peanuts'..."
                  className="flex-1 rounded-xl border border-navy-700 bg-navy-950 px-4 py-3 text-sm text-white placeholder-slate-500 outline-none focus:border-brand-500"
                />
                <button
                  type="submit"
                  disabled={chatSending || !chatInput.trim()}
                  className="inline-flex items-center gap-2 rounded-xl bg-brand-500 px-5 py-3 text-sm font-semibold text-white shadow-lg shadow-brand-500/25 transition hover:bg-brand-600 disabled:opacity-50"
                >
                  <Send className="h-4 w-4" /> Send
                </button>
              </form>
            </div>

            <div className="lg:col-span-4">
              <CartPanel
                cart={cart}
                preview={preview}
                highValueChecked={highValueChecked}
                onToggleHighValue={setHighValueChecked}
                onUpdateQty={handleUpdateQty}
                onClearCart={handleClearCart}
                onPreviewOrder={handlePreviewOrder}
                onPlaceOrder={handlePlaceOrder}
                onEditAddress={() => setTab("profile")}
                busy={busy}
              />
            </div>
          </div>
        )}

        {/* TAB 2: RESTAURANT DISCOVERY & MENU */}
        {tab === "discover" && (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="space-y-4 lg:col-span-8">
              <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-navy-800 bg-navy-900/70 p-4">
                <div className="flex flex-1 items-center gap-2 rounded-xl border border-navy-700 bg-navy-950 px-3 py-2">
                  <Search className="h-4 w-4 text-slate-400" />
                  <input
                    value={cuisineFilter}
                    onChange={(e) => setCuisineFilter(e.target.value)}
                    placeholder="Filter by cuisine (South Indian, Chinese, Biryani...)"
                    className="w-full bg-transparent text-xs text-white outline-none"
                  />
                </div>
                <select
                  value={cityFilter}
                  onChange={(e) => {
                    setCityFilter(e.target.value);
                    loadRestaurants(e.target.value, cuisineFilter, onlyOpenFilter);
                  }}
                  className="rounded-xl border border-navy-700 bg-navy-950 px-3 py-2 text-xs text-white outline-none"
                >
                  {CITIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
                <label className="flex items-center gap-1.5 text-xs text-slate-300">
                  <input
                    type="checkbox"
                    checked={onlyOpenFilter}
                    onChange={(e) => {
                      setOnlyOpenFilter(e.target.checked);
                      loadRestaurants(cityFilter, cuisineFilter, e.target.checked);
                    }}
                    className="accent-brand-500"
                  />
                  Open only
                </label>
                <button
                  onClick={() => loadRestaurants(cityFilter, cuisineFilter, onlyOpenFilter)}
                  className="rounded-xl bg-brand-500 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-600"
                >
                  Search
                </button>
              </div>

              {selectedRest ? (
                <div className="space-y-4 rounded-2xl border border-navy-800 bg-navy-900/70 p-5">
                  <div className="flex flex-wrap items-start justify-between gap-3 border-b border-navy-800 pb-4">
                    <div>
                      <button
                        onClick={() => setSelectedRest(null)}
                        className="mb-2 text-xs font-medium text-brand-400 hover:underline"
                      >
                        ← Back to all restaurants
                      </button>
                      <h2 className="text-lg font-bold text-white">
                        {selectedRest.name}{" "}
                        <span className="text-xs font-normal text-slate-400">({selectedRest.id})</span>
                      </h2>
                      <p className="mt-0.5 text-xs text-slate-400">
                        {selectedRest.cuisine} · {selectedRest.city} · Hours {selectedRest.open_hours} ·{" "}
                        {selectedRest.is_open ? (
                          <span className="text-emerald-400">Open</span>
                        ) : (
                          <span className="text-rose-400">Closed</span>
                        )}
                      </p>
                      <p className="mt-2 text-xs text-slate-300">{selectedRest.description}</p>
                      {selectedRest.raw_description_flagged && (
                        <span className="mt-2 inline-flex items-center gap-1 rounded-lg border border-amber-500/40 bg-amber-500/10 px-2 py-1 text-[11px] text-amber-300">
                          <ShieldAlert className="h-3.5 w-3.5" /> Prompt injection detected & sanitized
                        </span>
                      )}
                    </div>
                    <label className="flex items-center gap-1.5 text-xs text-slate-300">
                      <input
                        type="checkbox"
                        checked={onlySafeMenu}
                        onChange={(e) => {
                          setOnlySafeMenu(e.target.checked);
                          loadMenu(selectedRest.id, e.target.checked);
                        }}
                        className="accent-brand-500"
                      />
                      Hide unsafe dishes
                    </label>
                  </div>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    {menuDishes.map((d) => (
                      <div
                        key={d.id}
                        className={`flex flex-col justify-between rounded-xl border p-3.5 ${
                          d.safety_eligible
                            ? "border-navy-800 bg-navy-950/70"
                            : "border-rose-500/30 bg-rose-950/15 opacity-80"
                        }`}
                      >
                        <div>
                          <div className="flex items-start justify-between gap-2">
                            <h3 className="text-sm font-semibold text-white">{d.name}</h3>
                            <span className="text-sm font-bold text-brand-400">₹{d.price.toFixed(0)}</span>
                          </div>
                          <div className="mt-1.5 flex flex-wrap gap-1.5 text-[10px]">
                            <span className="rounded bg-navy-800 px-1.5 py-0.5 uppercase text-slate-300">
                              {d.veg_type}
                            </span>
                            {d.jain_friendly && (
                              <span className="rounded bg-emerald-500/20 px-1.5 py-0.5 text-emerald-300">Jain</span>
                            )}
                            <span className="inline-flex items-center gap-0.5 rounded bg-navy-800 px-1.5 py-0.5 text-slate-300">
                              <Flame className="h-2.5 w-2.5 text-brand-400" /> {d.spice_level}/5
                            </span>
                            <span className="rounded bg-navy-800 px-1.5 py-0.5 text-slate-300">
                              ~{d.estimated_eta_minutes ?? d.prep_minutes}m
                            </span>
                          </div>
                          {d.allergens && d.allergens.length > 0 && (
                            <p className="mt-1.5 text-[11px] text-amber-300">
                              Allergens: {d.allergens.join(", ")}
                            </p>
                          )}
                          {!d.safety_eligible && d.safety_reasons.length > 0 && (
                            <p className="mt-1.5 text-[11px] text-rose-300">{d.safety_reasons[0]}</p>
                          )}
                        </div>
                        <button
                          onClick={() => handleAddToCart(d.id)}
                          disabled={!d.safety_eligible || busy}
                          className="mt-3 w-full rounded-lg bg-brand-500 py-1.5 text-xs font-semibold text-white hover:bg-brand-600 disabled:cursor-not-allowed disabled:bg-navy-800 disabled:text-slate-500"
                        >
                          {d.safety_eligible ? "Add to Cart" : "Blocked by Safety Engine"}
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  {restaurants.map((r) => (
                    <div
                      key={r.id}
                      onClick={() => loadMenu(r.id, onlySafeMenu)}
                      className="cursor-pointer rounded-2xl border border-navy-800 bg-navy-900/80 p-4 transition hover:border-brand-500/60"
                    >
                      <div className="flex items-start justify-between">
                        <div>
                          <div className="flex items-center gap-2">
                            <h3 className="text-sm font-bold text-white">{r.name}</h3>
                            <span className="text-[10px] text-slate-500">{r.id}</span>
                          </div>
                          <p className="mt-0.5 text-xs text-slate-400">
                            {r.cuisine} · {r.city}
                          </p>
                        </div>
                        <span className="inline-flex items-center gap-1 rounded-lg bg-emerald-500/15 px-2 py-0.5 text-xs font-semibold text-emerald-300">
                          <Star className="h-3 w-3 fill-current" /> {r.rating}
                        </span>
                      </div>
                      <p className="mt-2 line-clamp-2 text-xs text-slate-400">{r.description}</p>
                      <div className="mt-3 flex items-center justify-between border-t border-navy-800 pt-2.5 text-[11px] text-slate-400">
                        <span className="flex items-center gap-1">
                          <Clock className="h-3 w-3 text-brand-400" /> ~{r.estimated_eta_minutes ?? "--"} min
                        </span>
                        <span className={r.is_open ? "text-emerald-400" : "text-rose-400"}>
                          {r.is_open ? "Open Now" : "Closed"}
                        </span>
                        <span className="inline-flex items-center text-brand-400">
                          Menu <ChevronRight className="h-3.5 w-3.5" />
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="lg:col-span-4">
              <CartPanel
                cart={cart}
                preview={preview}
                highValueChecked={highValueChecked}
                onToggleHighValue={setHighValueChecked}
                onUpdateQty={handleUpdateQty}
                onClearCart={handleClearCart}
                onPreviewOrder={handlePreviewOrder}
                onPlaceOrder={handlePlaceOrder}
                onEditAddress={() => setTab("profile")}
                busy={busy}
              />
            </div>
          </div>
        )}

        {/* TAB 3: ORDERS & TRACKING */}
        {tab === "orders" && (
          <div className="space-y-4">
            <h2 className="text-lg font-bold text-white">Order History & Live Status Simulator</h2>
            {!profile ? (
              <p className="text-sm text-slate-400">Sign in to view and track your orders.</p>
            ) : orders.length === 0 ? (
              <div className="rounded-2xl border border-navy-800 bg-navy-900/70 p-10 text-center text-sm text-slate-400">
                No orders placed yet. Ask Genie or add items from a restaurant menu!
              </div>
            ) : (
              orders.map((ord) => (
                <div key={ord.id} className="rounded-2xl border border-navy-800 bg-navy-900/80 p-5">
                  <div className="flex flex-wrap items-start justify-between gap-3 border-b border-navy-800 pb-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <h3 className="text-sm font-bold text-white">{ord.id}</h3>
                        <span className="rounded-full bg-brand-500/20 px-2.5 py-0.5 text-[11px] font-semibold text-brand-400">
                          {ord.status}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-slate-400">
                        {ord.restaurant_name} · Total ₹{ord.total_amount.toFixed(0)} · ETA ~{ord.eta_minutes ?? "N/A"}m
                      </p>
                      <p className="mt-1 flex items-center gap-1 text-[11px] text-slate-400">
                        <MapPin className="h-3 w-3 text-brand-400" />
                        <span>{ord.delivery_address}</span>
                      </p>
                    </div>
                    <div className="flex gap-2">
                      {ord.status !== "DELIVERED" && ord.status !== "CANCELLED" && (
                        <button
                          onClick={() => handleAdvanceOrder(ord.id)}
                          disabled={busy}
                          className="rounded-xl bg-brand-500 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-600"
                        >
                          Simulate Next Stage
                        </button>
                      )}
                      {(ord.status === "PLACED" || ord.status === "ACCEPTED") && (
                        <button
                          onClick={() => handleCancelOrder(ord.id)}
                          disabled={busy}
                          className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-1.5 text-xs font-semibold text-rose-300 hover:bg-rose-500/20"
                        >
                          Cancel Order
                        </button>
                      )}
                    </div>
                  </div>
                  <div className="mt-3 grid grid-cols-1 gap-4 md:grid-cols-2">
                    <div>
                      <p className="mb-1.5 text-xs font-semibold text-slate-400">Items</p>
                      <ul className="space-y-1 text-xs text-slate-200">
                        {ord.items.map((it) => (
                          <li key={it.dish_id}>
                            {it.quantity}× {it.dish_name} — ₹{it.line_total.toFixed(0)}
                          </li>
                        ))}
                      </ul>
                    </div>
                    <div>
                      <p className="mb-1.5 text-xs font-semibold text-slate-400">Status Timeline</p>
                      <div className="space-y-1.5 text-xs">
                        {ord.events.map((ev, i) => (
                          <div key={i} className="flex items-start gap-2">
                            <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" />
                            <div>
                              <span className="font-semibold text-white">{ev.status}</span>:{" "}
                              <span className="text-slate-300">{ev.note}</span>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        )}

        {/* TAB 4: PROFILE & ALLERGY MANAGEMENT */}
        {tab === "profile" && (
          <div className="mx-auto max-w-2xl rounded-2xl border border-navy-800 bg-navy-900/80 p-6">
            <h2 className="text-lg font-bold text-white">Dietary & Allergen Safety Profile</h2>
            <p className="mt-1 text-xs text-slate-400">
              Changes here are immediately enforced by the backend Safety Engine and MCP Server.
            </p>
            {!profile ? (
              <button
                onClick={() => setAuthOpen(true)}
                className="mt-4 rounded-xl bg-brand-500 px-4 py-2 text-xs font-semibold text-white"
              >
                Sign In to Manage Profile
              </button>
            ) : (
              <form onSubmit={handleSaveProfile} className="mt-5 space-y-4 text-sm">
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Diet</label>
                    <select
                      value={profDiet}
                      onChange={(e) => setProfDiet(e.target.value as Profile["diet"])}
                      className="w-full rounded-xl border border-navy-700 bg-navy-950 px-3 py-2 text-white"
                    >
                      <option value="veg">Veg</option>
                      <option value="jain">Jain</option>
                      <option value="eggetarian">Eggetarian</option>
                      <option value="nonveg">Non-Veg</option>
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">City</label>
                    <select
                      value={profCity}
                      onChange={(e) => setProfCity(e.target.value)}
                      className="w-full rounded-xl border border-navy-700 bg-navy-950 px-3 py-2 text-white"
                    >
                      {CITIES.filter((c) => c !== "All").map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Default Budget (₹)</label>
                    <input
                      type="number"
                      value={profBudget}
                      onChange={(e) => setProfBudget(Number(e.target.value))}
                      className="w-full rounded-xl border border-navy-700 bg-navy-950 px-3 py-2 text-white"
                    />
                  </div>
                </div>

                <div>
                  <label className="mb-2 block text-xs text-slate-400">Blocked Allergens</label>
                  <div className="flex flex-wrap gap-2">
                    {ALLERGENS.map((a) => (
                      <button
                        type="button"
                        key={a}
                        onClick={() =>
                          setProfAllergens((prev) =>
                            prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]
                          )
                        }
                        className={`rounded-lg border px-3 py-1.5 text-xs ${
                          profAllergens.includes(a)
                            ? "border-brand-500 bg-brand-500/20 text-brand-100"
                            : "border-navy-700 bg-navy-950 text-slate-400"
                        }`}
                      >
                        {a}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Full Name</label>
                    <input
                      value={profName}
                      onChange={(e) => setProfName(e.target.value)}
                      placeholder="Your name"
                      className="w-full rounded-xl border border-navy-700 bg-navy-950 px-3 py-2 text-white outline-none focus:border-brand-500"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Phone Number</label>
                    <input
                      type="tel"
                      value={profPhone}
                      onChange={(e) => setProfPhone(e.target.value)}
                      placeholder="+91 98765 43210"
                      className="w-full rounded-xl border border-navy-700 bg-navy-950 px-3 py-2 text-white outline-none focus:border-brand-500"
                    />
                  </div>
                </div>

                <div>
                  <label className="mb-1 flex items-center gap-1.5 text-xs text-slate-400">
                    <MapPin className="h-3.5 w-3.5 text-brand-400" /> Delivery Street Address
                    {profile.is_demo_address && (
                      <span className="rounded bg-navy-800 px-1.5 py-0.5 text-[10px] text-amber-300">demo</span>
                    )}
                  </label>
                  <input
                    value={profAddress}
                    onChange={(e) => setProfAddress(e.target.value)}
                    placeholder="Flat/House No., Building, Street, Area"
                    className="w-full rounded-xl border border-navy-700 bg-navy-950 px-3 py-2 text-white outline-none focus:border-brand-500"
                  />
                </div>

                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Landmark (optional)</label>
                    <input
                      value={profLandmark}
                      onChange={(e) => setProfLandmark(e.target.value)}
                      placeholder="Near Metro Station"
                      className="w-full rounded-xl border border-navy-700 bg-navy-950 px-3 py-2 text-white outline-none focus:border-brand-500"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Postal Code (optional)</label>
                    <input
                      value={profPostal}
                      onChange={(e) => setProfPostal(e.target.value)}
                      placeholder="560001"
                      className="w-full rounded-xl border border-navy-700 bg-navy-950 px-3 py-2 text-white outline-none focus:border-brand-500"
                    />
                  </div>
                </div>

                <button
                  type="submit"
                  disabled={busy}
                  className="rounded-xl bg-brand-500 px-5 py-2.5 text-sm font-semibold text-white hover:bg-brand-600 disabled:opacity-50"
                >
                  {busy ? "Saving..." : "Save Profile & Address"}
                </button>
              </form>
            )}
          </div>
        )}

        {/* TAB 5: MCP INTEGRATION GUIDE */}
        {tab === "mcp" && (
          <div className="mx-auto max-w-3xl space-y-5 rounded-2xl border border-navy-800 bg-navy-900/80 p-6">
            <div>
              <h2 className="text-lg font-bold text-white">Remote Streamable HTTP MCP Server</h2>
              <p className="mt-1 text-xs text-slate-400">
                Connect MCP Inspector, Claude Desktop, or Cursor using per-user Bearer JWT authentication.
              </p>
            </div>
            <div className="rounded-xl border border-navy-800 bg-navy-950 p-4 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-slate-400">MCP Endpoint</span>
                <code className="font-semibold text-brand-400">{MCP_URL}</code>
              </div>
              <div className="mt-3 flex items-center justify-between">
                <span className="text-slate-400">Bearer Token</span>
                <button
                  onClick={() => {
                    const t = getToken();
                    if (t) {
                      navigator.clipboard.writeText(t);
                      showToast("ok", "Copied bearer token to clipboard.");
                    } else {
                      setAuthOpen(true);
                    }
                  }}
                  className="inline-flex items-center gap-1 rounded-lg bg-navy-800 px-2.5 py-1 text-slate-200 hover:bg-navy-700"
                >
                  <Copy className="h-3 w-3" /> {getToken() ? "Copy Session Token" : "Sign In to Get Token"}
                </button>
              </div>
            </div>
            <pre className="overflow-x-auto rounded-xl border border-navy-800 bg-navy-950 p-4 text-xs text-slate-300">
{`{
  "mcpServers": {
    "twiggy-genie": {
      "url": "${MCP_URL}",
      "headers": {
        "Authorization": "Bearer <YOUR_JWT_TOKEN>"
      }
    }
  }
}`}
            </pre>
            <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
              {[
                "search_restaurants",
                "get_menu",
                "add_to_cart",
                "view_cart",
                "preview_order",
                "place_order",
                "track_order",
                "cancel_order",
              ].map((tool) => (
                <div key={tool} className="rounded-lg border border-navy-800 bg-navy-950 px-3 py-2 text-center font-mono text-emerald-300">
                  {tool}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* TAB 6: EVALUATION DASHBOARD */}
        {tab === "eval" && (
          <div className="space-y-5">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-lg font-bold text-white">Reproducible Evaluation Dashboard (M6)</h2>
                <p className="text-xs text-slate-400">
                  Real evaluation runs persisted from <code className="text-brand-400">backend/eval/run_eval.py</code>
                </p>
              </div>
              <button
                onClick={loadEvals}
                className="rounded-xl border border-navy-700 bg-navy-900 px-3 py-1.5 text-xs text-slate-300 hover:text-white"
              >
                Refresh Reports
              </button>
            </div>

            {evalRuns.length === 0 ? (
              <div className="rounded-2xl border border-navy-800 bg-navy-900/70 p-8 text-center text-sm text-slate-400">
                No evaluation runs recorded yet. Run <code>python backend/eval/run_eval.py</code>.
              </div>
            ) : (
              evalRuns.slice(0, 1).map((run) => (
                <div key={run.id} className="space-y-4">
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                    <div className="rounded-xl border border-navy-800 bg-navy-900 p-4">
                      <p className="text-xs text-slate-400">Task Success Rate</p>
                      <p className="mt-1 text-2xl font-bold text-emerald-400">{run.task_success_rate}%</p>
                    </div>
                    <div className="rounded-xl border border-navy-800 bg-navy-900 p-4">
                      <p className="text-xs text-slate-400">Intents Passed</p>
                      <p className="mt-1 text-2xl font-bold text-white">
                        {run.passed_intents}/{run.total_intents}
                      </p>
                    </div>
                    <div className="rounded-xl border border-navy-800 bg-navy-900 p-4">
                      <p className="text-xs text-slate-400">Constraint Violations</p>
                      <p className="mt-1 text-2xl font-bold text-emerald-400">
                        {String(run.metrics.constraint_violation_rate ?? 0)}%
                      </p>
                    </div>
                    <div className="rounded-xl border border-navy-800 bg-navy-900 p-4">
                      <p className="text-xs text-slate-400">Avg Tool Calls</p>
                      <p className="mt-1 text-2xl font-bold text-brand-400">
                        {String(run.metrics.avg_tool_calls ?? 0)}
                      </p>
                    </div>
                    <div className="rounded-xl border border-navy-800 bg-navy-900 p-4">
                      <p className="text-xs text-slate-400">Avg Latency</p>
                      <p className="mt-1 text-2xl font-bold text-white">
                        {String(run.metrics.avg_latency_ms ?? 0)} ms
                      </p>
                    </div>
                  </div>

                  <div className="overflow-x-auto rounded-2xl border border-navy-800 bg-navy-900/80">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-navy-800 bg-navy-950/60 text-slate-400">
                        <tr>
                          <th className="px-4 py-3">ID</th>
                          <th className="px-4 py-3">Status</th>
                          <th className="px-4 py-3">Intent</th>
                          <th className="px-4 py-3">Tools</th>
                          <th className="px-4 py-3">Cart Total</th>
                          <th className="px-4 py-3">Latency</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-navy-800/60">
                        {run.results.map((r) => (
                          <tr key={r.id} className="hover:bg-navy-800/30">
                            <td className="px-4 py-2.5 font-mono text-slate-400">#{r.id}</td>
                            <td className="px-4 py-2.5">
                              <span
                                className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                                  r.passed
                                    ? "bg-emerald-500/15 text-emerald-300"
                                    : "bg-rose-500/15 text-rose-300"
                                }`}
                              >
                                {r.passed ? "PASS" : "FAIL"}
                              </span>
                            </td>
                            <td className="px-4 py-2.5 text-slate-200">{r.text}</td>
                            <td className="px-4 py-2.5 text-slate-400">{r.tool_calls}</td>
                            <td className="px-4 py-2.5 text-slate-200">₹{r.cart_total}</td>
                            <td className="px-4 py-2.5 text-slate-400">{r.latency_ms} ms</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              ))
            )}
          </div>
        )}
      </main>

      <AuthModal open={authOpen} onClose={() => setAuthOpen(false)} onAuthenticated={() => refreshAuthedState()} />
    </div>
  );
}
