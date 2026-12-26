"use client";

import React, { useState } from "react";
import { Shield, Sparkles, X } from "lucide-react";
import { api, setToken, Profile } from "@/lib/api";

interface AuthModalProps {
  open: boolean;
  onClose: () => void;
  onAuthenticated: (profile: Profile) => void;
}

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const ALLERGENS = ["peanut", "dairy", "gluten", "soy", "tree_nut", "egg", "shellfish"];

export function AuthModal({ open, onClose, onAuthenticated }: AuthModalProps) {
  const [mode, setMode] = useState<"demo" | "login" | "signup">("demo");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("Arjun Mehta");
  const [phone, setPhone] = useState("");
  const [address, setAddress] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [diet, setDiet] = useState("veg");
  const [allergens, setAllergens] = useState<string[]>(["peanut"]);
  const [budget, setBudget] = useState(500);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      if (mode === "demo") {
        const { token } = await api.demoToken({ diet, allergens, city, budget });
        setToken(token);
        const profile = await api.profile();
        onAuthenticated(profile);
        onClose();
      } else if (mode === "login") {
        const res = await api.login(email, password);
        setToken(res.token);
        onAuthenticated(res.user);
        onClose();
      } else {
        const res = await api.signup({
          email,
          password,
          full_name: fullName,
          phone: phone.trim() || undefined,
          address: address.trim() || undefined,
          city,
          diet,
          allergens,
          default_budget: budget,
        });
        setToken(res.token);
        onAuthenticated(res.user);
        onClose();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="relative w-full max-w-md rounded-2xl border border-navy-700 bg-navy-900 p-6 shadow-2xl">
        <button
          onClick={onClose}
          className="absolute right-4 top-4 rounded-lg p-1 text-slate-400 hover:bg-navy-800 hover:text-white"
        >
          <X className="h-5 w-5" />
        </button>

        <div className="mb-5 flex items-center gap-2.5">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-500/20 text-brand-400">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-white">Twiggy Genie Access</h2>
            <p className="text-xs text-slate-400">Isolated JWT session for Commerce & MCP</p>
          </div>
        </div>

        <div className="mb-5 grid grid-cols-3 gap-1 rounded-xl bg-navy-950 p-1 text-xs font-medium">
          {(["demo", "login", "signup"] as const).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => {
                setMode(m);
                setError(null);
              }}
              className={`rounded-lg py-2 capitalize transition ${
                mode === m ? "bg-brand-500 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              {m === "demo" ? "Instant Demo" : m}
            </button>
          ))}
        </div>

        {error && (
          <div className="mb-4 rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-3.5 text-sm">
          {mode !== "demo" && (
            <>
              {mode === "signup" && (
                <>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Full Name</label>
                    <input
                      required
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      className="w-full rounded-xl border border-navy-700 bg-navy-950 px-3 py-2 text-white outline-none focus:border-brand-500"
                    />
                  </div>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                      <label className="mb-1 block text-xs text-slate-400">Phone (optional)</label>
                      <input
                        type="tel"
                        value={phone}
                        onChange={(e) => setPhone(e.target.value)}
                        placeholder="+91 98765 43210"
                        className="w-full rounded-xl border border-navy-700 bg-navy-950 px-3 py-2 text-white outline-none focus:border-brand-500"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs text-slate-400">Delivery Address</label>
                      <input
                        value={address}
                        onChange={(e) => setAddress(e.target.value)}
                        placeholder="Flat, Street, Area"
                        className="w-full rounded-xl border border-navy-700 bg-navy-950 px-3 py-2 text-white outline-none focus:border-brand-500"
                      />
                    </div>
                  </div>
                </>
              )}
              <div>
                <label className="mb-1 block text-xs text-slate-400">Email</label>
                <input
                  required
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="w-full rounded-xl border border-navy-700 bg-navy-950 px-3 py-2 text-white outline-none focus:border-brand-500"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Password</label>
                <input
                  required
                  type="password"
                  minLength={6}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full rounded-xl border border-navy-700 bg-navy-950 px-3 py-2 text-white outline-none focus:border-brand-500"
                />
              </div>
            </>
          )}

          {mode !== "login" && (
            <>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block text-xs text-slate-400">City</label>
                  <select
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                    className="w-full rounded-xl border border-navy-700 bg-navy-950 px-3 py-2 text-white outline-none focus:border-brand-500"
                  >
                    {CITIES.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs text-slate-400">Diet</label>
                  <select
                    value={diet}
                    onChange={(e) => setDiet(e.target.value)}
                    className="w-full rounded-xl border border-navy-700 bg-navy-950 px-3 py-2 text-white outline-none focus:border-brand-500"
                  >
                    <option value="veg">Veg</option>
                    <option value="jain">Jain</option>
                    <option value="eggetarian">Eggetarian</option>
                    <option value="nonveg">Non-Veg</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="mb-1 block text-xs text-slate-400">Default Budget (₹)</label>
                <input
                  type="number"
                  min={100}
                  max={50000}
                  value={budget}
                  onChange={(e) => setBudget(Number(e.target.value))}
                  className="w-full rounded-xl border border-navy-700 bg-navy-950 px-3 py-2 text-white outline-none focus:border-brand-500"
                />
              </div>

              <div>
                <label className="mb-1.5 flex items-center gap-1 text-xs text-slate-400">
                  <Shield className="h-3.5 w-3.5 text-brand-400" /> Allergens to Block
                </label>
                <div className="flex flex-wrap gap-1.5">
                  {ALLERGENS.map((a) => (
                    <button
                      type="button"
                      key={a}
                      onClick={() => toggleAllergen(a)}
                      className={`rounded-lg border px-2.5 py-1 text-xs transition ${
                        allergens.includes(a)
                          ? "border-brand-500 bg-brand-500/20 text-brand-100"
                          : "border-navy-700 bg-navy-950 text-slate-400 hover:text-white"
                      }`}
                    >
                      {a}
                    </button>
                  ))}
                </div>
              </div>
            </>
          )}

          <button
            type="submit"
            disabled={loading}
            className="mt-2 w-full rounded-xl bg-brand-500 py-2.5 font-semibold text-white shadow-lg shadow-brand-500/25 transition hover:bg-brand-600 disabled:opacity-50"
          >
            {loading
              ? "Authenticating..."
              : mode === "demo"
              ? "Launch Isolated Demo Session"
              : mode === "login"
              ? "Sign In"
              : "Create Account"}
          </button>
        </form>
      </div>
    </div>
  );
}
