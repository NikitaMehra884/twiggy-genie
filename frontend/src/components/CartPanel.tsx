"use client";

import React from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  MapPin,
  Minus,
  Plus,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Trash2,
} from "lucide-react";
import { Cart, PreviewOrder } from "@/lib/api";

interface CartPanelProps {
  cart: Cart | null;
  preview: PreviewOrder | null;
  highValueChecked: boolean;
  onToggleHighValue: (v: boolean) => void;
  onUpdateQty: (dishId: string, qty: number) => void;
  onClearCart: () => void;
  onPreviewOrder: () => void;
  onPlaceOrder: (confirmationId: string, highValueConfirmed: boolean) => void;
  onEditAddress?: () => void;
  busy: boolean;
}

export function CartPanel({
  cart,
  preview,
  highValueChecked,
  onToggleHighValue,
  onUpdateQty,
  onClearCart,
  onPreviewOrder,
  onPlaceOrder,
  onEditAddress,
  busy,
}: CartPanelProps) {
  const items = cart?.items || [];
  const deliveryAddress = (preview?.delivery_address || cart?.delivery_address || "").trim();
  const hasAddress = deliveryAddress.length >= 5;

  return (
    <aside className="flex flex-col rounded-2xl border border-navy-700/80 bg-navy-900/90 p-5 shadow-2xl backdrop-blur">
      <div className="mb-4 flex items-center justify-between border-b border-navy-800 pb-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-500/15 text-brand-400">
            <ShoppingBag className="h-5 w-5" />
          </div>
          <div>
            <h3 className="text-sm font-semibold text-white">Live Cart</h3>
            <p className="text-xs text-slate-400">
              {cart?.restaurant_name ? `${cart.restaurant_name} (${cart.restaurant_id})` : "Synced with Commerce API"}
            </p>
          </div>
        </div>
        {items.length > 0 && (
          <button
            onClick={onClearCart}
            disabled={busy}
            className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs text-slate-400 transition hover:bg-navy-800 hover:text-rose-400 disabled:opacity-50"
            title="Clear cart"
          >
            <Trash2 className="h-3.5 w-3.5" /> Clear
          </button>
        )}
      </div>

      {/* Safety & Diet Status */}
      {cart && (
        <div className="mb-4 grid grid-cols-3 gap-2 text-[11px]">
          <div
            className={`flex items-center gap-1 rounded-lg border px-2 py-1.5 ${
              cart.diet_ok
                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                : "border-rose-500/30 bg-rose-500/10 text-rose-300"
            }`}
          >
            <ShieldCheck className="h-3.5 w-3.5 shrink-0" />
            <span>Diet OK</span>
          </div>
          <div
            className={`flex items-center gap-1 rounded-lg border px-2 py-1.5 ${
              cart.allergens_ok
                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                : "border-rose-500/30 bg-rose-500/10 text-rose-300"
            }`}
          >
            <ShieldCheck className="h-3.5 w-3.5 shrink-0" />
            <span>Allergy Safe</span>
          </div>
          <div
            className={`flex items-center gap-1 rounded-lg border px-2 py-1.5 ${
              cart.budget_ok
                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                : "border-amber-500/30 bg-amber-500/10 text-amber-300"
            }`}
          >
            <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
            <span>{cart.budget_ok ? "In Budget" : "Over Budget"}</span>
          </div>
        </div>
      )}

      {/* Items */}
      {items.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center py-10 text-center">
          <div className="mb-3 rounded-2xl bg-navy-800/80 p-4 text-slate-500">
            <Sparkles className="h-7 w-7" />
          </div>
          <p className="text-sm font-medium text-slate-300">Your cart is empty</p>
          <p className="mt-1 max-w-[220px] text-xs text-slate-500">
            Ask Genie for a meal or add dishes from the restaurant menu.
          </p>
        </div>
      ) : (
        <div className="space-y-3 overflow-y-auto pr-1" style={{ maxHeight: "280px" }}>
          {items.map((item) => (
            <div
              key={item.dish_id}
              className="flex items-start justify-between gap-3 rounded-xl border border-navy-800 bg-navy-950/60 p-3"
            >
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1.5">
                  <span
                    className={`h-2 w-2 rounded-full ${
                      item.veg_type === "veg"
                        ? "bg-emerald-400"
                        : item.veg_type === "egg"
                        ? "bg-amber-400"
                        : "bg-rose-500"
                    }`}
                  />
                  <p className="truncate text-xs font-semibold text-white">{item.dish_name}</p>
                </div>
                <p className="mt-0.5 text-[11px] text-slate-400">
                  ₹{item.unit_price.toFixed(0)} · Spice {item.spice_level}/5
                  {item.jain_friendly ? " · Jain" : ""}
                </p>
              </div>

              <div className="flex flex-col items-end gap-1.5">
                <div className="flex items-center rounded-lg border border-navy-700 bg-navy-900">
                  <button
                    onClick={() => onUpdateQty(item.dish_id, item.quantity - 1)}
                    disabled={busy}
                    className="p-1 text-slate-300 hover:text-white disabled:opacity-40"
                    aria-label={`Decrease quantity of ${item.dish_name}`}
                  >
                    <Minus className="h-3 w-3" />
                  </button>
                  <span className="px-2 text-xs font-semibold text-white">{item.quantity}</span>
                  <button
                    onClick={() => onUpdateQty(item.dish_id, item.quantity + 1)}
                    disabled={busy}
                    className="p-1 text-slate-300 hover:text-white disabled:opacity-40"
                    aria-label={`Increase quantity of ${item.dish_name}`}
                  >
                    <Plus className="h-3 w-3" />
                  </button>
                </div>
                <span className="text-xs font-semibold text-slate-200">₹{item.line_total.toFixed(0)}</span>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Warnings */}
      {cart && cart.safety_warnings.length > 0 && (
        <div className="mt-3 space-y-1.5 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
          {cart.safety_warnings.map((w, i) => (
            <div key={i} className="flex items-start gap-2">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
              <span>{w}</span>
            </div>
          ))}
        </div>
      )}

      {/* Totals & Actions */}
      {items.length > 0 && cart && (
        <div className="mt-4 space-y-2.5 border-t border-navy-800 pt-3 text-xs">
          <div className="flex justify-between text-slate-400">
            <span>Subtotal ({cart.item_count} {cart.item_count === 1 ? "item" : "items"})</span>
            <span>₹{cart.subtotal.toFixed(0)}</span>
          </div>
          <div className="flex justify-between text-slate-400">
            <span>Delivery Fee {cart.subtotal >= 499 ? "(Free ≥ ₹499)" : ""}</span>
            <span>{cart.delivery_fee === 0 ? "FREE" : `₹${cart.delivery_fee.toFixed(0)}`}</span>
          </div>
          {cart.eta_minutes && (
            <div className="flex items-center justify-between text-slate-400">
              <span className="flex items-center gap-1">
                <Clock className="h-3.5 w-3.5 text-brand-400" /> Estimated ETA
              </span>
              <span className="text-slate-200">
                ~{cart.eta_minutes} min {!cart.eta_verified && "(demo)"}
              </span>
            </div>
          )}
          <div className="flex justify-between border-t border-navy-800 pt-2 text-sm font-bold text-white">
            <span>Total</span>
            <span className="text-brand-400">₹{cart.total_amount.toFixed(0)}</span>
          </div>

          <div
            className={`rounded-xl border p-2.5 text-[11px] ${
              hasAddress
                ? "border-navy-800 bg-navy-950/70 text-slate-300"
                : "border-rose-500/40 bg-rose-500/10 text-rose-200"
            }`}
          >
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-start gap-1.5">
                <MapPin className={`mt-0.5 h-3.5 w-3.5 shrink-0 ${hasAddress ? "text-brand-400" : "text-rose-400"}`} />
                <div>
                  <span className="font-semibold text-white">
                    {hasAddress ? "Delivering to" : "Delivery address required"}
                  </span>
                  {hasAddress ? (
                    <p className="mt-0.5 text-slate-300">
                      {deliveryAddress}
                      {(preview?.is_demo_address ?? cart.is_demo_address) && (
                        <span className="ml-1 rounded bg-navy-800 px-1.5 py-0.5 text-[10px] text-amber-300">demo</span>
                      )}
                    </p>
                  ) : (
                    <p className="mt-0.5 text-rose-200">Add a valid delivery address before previewing or placing an order.</p>
                  )}
                </div>
              </div>
              {onEditAddress && (
                <button
                  type="button"
                  onClick={onEditAddress}
                  className="shrink-0 rounded-lg bg-navy-800 px-2 py-1 text-[10px] font-medium text-brand-300 hover:bg-navy-700"
                >
                  {hasAddress ? "Edit" : "Add"}
                </button>
              )}
            </div>
          </div>

          {!preview ? (
            <button
              onClick={onPreviewOrder}
              disabled={busy || !hasAddress}
              className="mt-2 w-full rounded-xl bg-brand-500 px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-brand-500/25 transition hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-50"
            >
              Preview Order & Get Confirmation ID
            </button>
          ) : (
            <div className="mt-2 space-y-2.5 rounded-xl border border-brand-500/40 bg-brand-500/10 p-3">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-brand-100">Confirmation Ready</span>
                <code className="rounded bg-navy-950 px-1.5 py-0.5 text-[10px] text-brand-400">
                  {preview.confirmation_id}
                </code>
              </div>

              {preview.requires_high_value_approval && (
                <label className="flex cursor-pointer items-start gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 p-2 text-[11px] text-amber-100">
                  <input
                    type="checkbox"
                    checked={highValueChecked}
                    onChange={(e) => onToggleHighValue(e.target.checked)}
                    className="mt-0.5 accent-brand-500"
                  />
                  <span>
                    I explicitly confirm this high-value order of ₹{cart.total_amount.toFixed(0)} (exceeds ₹
                    {preview.high_value_threshold}).
                  </span>
                </label>
              )}

              <button
                onClick={() => onPlaceOrder(preview.confirmation_id, highValueChecked)}
                disabled={busy || (preview.requires_high_value_approval && !highValueChecked)}
                className="w-full rounded-xl bg-emerald-500 px-4 py-2.5 text-sm font-semibold text-navy-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Confirm & Place Order
              </button>
            </div>
          )}
        </div>
      )}
    </aside>
  );
}
