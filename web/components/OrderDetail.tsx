"use client";

import Link from "next/link";
import { useState } from "react";
import { Alert, Button, Card, ErrorState, GradeBadge, Loading, SimulationNotice, StatusBadge } from "@/components/ui";
import { ApiError, api, useApi } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { ESCROW_ENTRY_LABEL, ESCROW_STATE_LABEL, ORDER_STATUS_LABEL, formatDateTime, kg, taka } from "@/lib/format";
import type { EscrowAccount, Order } from "@/lib/types";

const STEPS = [
  { key: "placed", label: "Order placed", detail: "Simulated payment held in escrow" },
  { key: "delivered", label: "Delivered", detail: "Recorded by an administrator" },
  { key: "completed", label: "Confirmed", detail: "Buyer confirmed; escrow released" },
] as const;

/** Order tracking + escrow ledger. Used by buyers (/orders/[id]) and administrators (/admin/orders/[id]). */
export function OrderDetail({ id, backHref }: { id: string; backHref: string }) {
  const { user } = useAuth();
  const order = useApi<Order>(`/orders/${id}/`);
  const escrow = useApi<EscrowAccount>(order.data ? `/escrow/accounts/${order.data.escrow_id}/` : null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [confirmingCancel, setConfirmingCancel] = useState(false);

  if (order.loading) return <Loading />;
  if (order.error) {
    return order.error.status === 404
      ? <ErrorState error={{ message: "This order does not exist." }} />
      : <ErrorState error={order.error} onRetry={order.reload} />;
  }
  const item = order.data!;

  async function act(action: "mark-delivered" | "confirm-delivery" | "cancel") {
    setBusy(action);
    setError("");
    try {
      await api<Order>(`/orders/${id}/${action}/`, { method: "POST" });
    } catch (caught) {
      setError((caught as ApiError).message);
    }
    setConfirmingCancel(false);
    setBusy("");
    order.reload();   // always re-read the truth from the server
    escrow.reload();
  }

  const reached = item.status === "cancelled" ? -1 : STEPS.findIndex((step) => step.key === item.status);
  const stamps = [item.placed_at, item.delivered_at, item.completed_at];

  return (
    <>
      <Link href={backHref} className="text-sm font-medium text-leaf-700 underline">← Back to orders</Link>
      <div className="mb-6 mt-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-stone-900">{item.order_code}</h1>
          <p className="text-sm text-stone-600">Placed {formatDateTime(item.placed_at)} by {item.buyer_name}</p>
        </div>
        <StatusBadge status={item.status} label={ORDER_STATUS_LABEL[item.status]} />
      </div>

      {error && <div className="mb-4"><Alert>{error}</Alert></div>}

      <div className="grid gap-6 lg:grid-cols-[1.3fr_1fr]">
        <div className="space-y-6">
          <Card className="p-5">
            <h2 className="font-bold text-stone-900">Tracking</h2>
            {item.status === "cancelled" ? (
              <p className="mt-3 text-sm text-stone-700">
                Cancelled {item.cancelled_at && formatDateTime(item.cancelled_at)}. The reserved stock went back to the
                listing and the simulated funds were returned.
              </p>
            ) : (
              <ol className="mt-4 space-y-4">
                {STEPS.map((step, index) => {
                  const done = index <= reached;
                  return (
                    <li key={step.key} className="flex gap-3">
                      <span aria-hidden className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold ${done ? "bg-leaf-700 text-white" : "border border-stone-300 text-stone-400"}`}>
                        {done ? "✓" : index + 1}
                      </span>
                      <div className="text-sm">
                        <p className={`font-semibold ${done ? "text-stone-900" : "text-stone-500"}`}>
                          {step.label} <span className="sr-only">{done ? "(done)" : "(not yet)"}</span>
                        </p>
                        <p className="text-stone-600">{done && stamps[index] ? formatDateTime(stamps[index]!) : step.detail}</p>
                      </div>
                    </li>
                  );
                })}
              </ol>
            )}

            <div className="mt-5 flex flex-wrap gap-3 border-t border-stone-100 pt-4">
              {user?.role === "admin" && item.status === "placed" && (
                <Button onClick={() => act("mark-delivered")} busy={busy === "mark-delivered"}>Mark as delivered</Button>
              )}
              {user?.role === "buyer" && item.status === "delivered" && (
                <Button onClick={() => act("confirm-delivery")} busy={busy === "confirm-delivery"}>
                  I received the goods: confirm delivery
                </Button>
              )}
              {item.status === "placed" && !confirmingCancel && (
                <Button variant="danger" onClick={() => setConfirmingCancel(true)}>Cancel order</Button>
              )}
              {confirmingCancel && (
                <div className="flex flex-wrap items-center gap-3 text-sm">
                  <span>Cancel this order? This cannot be undone.</span>
                  <Button variant="danger" onClick={() => act("cancel")} busy={busy === "cancel"}>Yes, cancel it</Button>
                  <Button variant="secondary" onClick={() => setConfirmingCancel(false)}>Keep order</Button>
                </div>
              )}
              {item.status === "delivered" && user?.role === "admin" && (
                <p className="text-sm text-stone-600">Waiting for the buyer to confirm delivery.</p>
              )}
              {item.status === "delivered" && user?.role === "buyer" && (
                <p className="w-full text-xs text-stone-600">Confirming releases the simulated escrow to the seller and cannot be undone.</p>
              )}
            </div>
          </Card>

          <Card className="p-5">
            <h2 className="font-bold text-stone-900">Order summary</h2>
            <dl className="mt-3 space-y-2 text-sm">
              <Row label="Crop">{item.crop_name} <GradeBadge grade={item.grade} /></Row>
              <Row label="Batch">{item.batch_code} · {item.region}</Row>
              <Row label="Quantity">{kg(item.quantity_kg)}</Row>
              <Row label="Unit price">{taka(item.unit_price)} / kg</Row>
              <Row label="Deliver to">{item.delivery_address}</Row>
              {item.note && <Row label="Note">{item.note}</Row>}
              <div className="flex justify-between border-t border-stone-200 pt-2 text-base font-bold">
                <dt>Total</dt><dd className="tabular-nums">{taka(item.total_amount)}</dd>
              </div>
            </dl>
          </Card>
        </div>

        <div className="space-y-4">
          <SimulationNotice />
          <Card className="p-5">
            <h2 className="font-bold text-stone-900">Escrow</h2>
            {escrow.loading ? <Loading /> : escrow.error ? <ErrorState error={escrow.error} onRetry={escrow.reload} /> : (
              <>
                <dl className="mt-3 space-y-2 text-sm">
                  <Row label="State"><StatusBadge status={escrow.data!.state} label={ESCROW_STATE_LABEL[escrow.data!.state]} /></Row>
                  <Row label="Order value">{taka(escrow.data!.amount)}</Row>
                  <Row label="Held now">{taka(escrow.data!.held_amount)}</Row>
                </dl>
                <h3 className="mt-5 text-sm font-semibold text-stone-900">Transaction history</h3>
                <ol className="mt-2 space-y-3 border-l-2 border-leaf-200 pl-4 text-sm">
                  {escrow.data!.entries.map((entry) => (
                    <li key={entry.id}>
                      <p className="font-medium text-stone-900">{ESCROW_ENTRY_LABEL[entry.entry_type] ?? entry.entry_type}</p>
                      <p className="text-xs text-stone-600">
                        {formatDateTime(entry.created_at)}
                        {Number(entry.amount) > 0 && <> · <span className="tabular-nums">{taka(entry.amount)}</span></>}
                        {entry.actor_name && <> · {entry.actor_name}</>} · audit #{entry.audit_sequence}
                      </p>
                    </li>
                  ))}
                </ol>
              </>
            )}
          </Card>
        </div>
      </div>
    </>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-4">
      <dt className="text-stone-600">{label}</dt>
      <dd className="flex items-center gap-2 text-right font-medium text-stone-900">{children}</dd>
    </div>
  );
}
