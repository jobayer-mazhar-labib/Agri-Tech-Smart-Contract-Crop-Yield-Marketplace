"use client";

import { ErrorState, Loading, PageHeader, Stat } from "@/components/ui";
import { useApi } from "@/lib/api";
import { taka } from "@/lib/format";
import type { Analytics } from "@/lib/types";

export default function AdminDashboard() {
  const summary = useApi<Analytics>("/analytics/summary/");
  if (summary.loading) return <Loading />;
  if (summary.error) return <ErrorState error={summary.error} onRetry={summary.reload} />;
  const s = summary.data!;
  const pendingAgents = s.agents_by_status.pending;

  return (
    <>
      <PageHeader title="Administrator dashboard" subtitle="Live numbers from the database." />

      <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-stone-600">Needs attention</h2>
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat label="Agents waiting for approval" value={pendingAgents} href="/admin/agents" hint={pendingAgents ? "Review applications" : "Nothing waiting"} />
        <Stat label="Orders awaiting delivery" value={s.orders.by_status.placed} href="/admin/orders" hint="Record delivery when goods arrive" />
        <Stat label="Batches not graded" value={s.batches.by_grade.ungraded} href="/admin/batches" hint="Cannot be listed until graded" />
      </div>

      <h2 className="mb-3 mt-8 text-sm font-semibold uppercase tracking-wide text-stone-600">Totals</h2>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Registered users" value={s.users.total} hint={`${s.users.buyers} buyers · ${s.users.agents} agents · ${s.users.admins} admins`} />
        <Stat label="Field agents" value={s.users.agents} hint={`${s.agents_by_status.approved} approved`} href="/admin/agents" />
        <Stat label="Crop batches" value={s.batches.total} href="/admin/batches" />
        <Stat label="Marketplace listings" value={s.listings.total} hint={`${s.listings.active} active · ${s.listings.sold_out} sold out`} href="/marketplace" />
        <Stat label="Orders" value={s.orders.total} hint={`Value ${taka(s.orders.total_value)} (excl. cancelled)`} href="/admin/orders" />
        <Stat label="Completed orders" value={s.orders.by_status.completed} />
        <Stat label="Pending orders" value={s.orders.pending} hint="Placed or delivered, not yet confirmed" />
        <Stat label="Cancelled orders" value={s.orders.by_status.cancelled} />
      </div>

      <h2 className="mb-3 mt-8 text-sm font-semibold uppercase tracking-wide text-stone-600">Escrow ledger (simulated)</h2>
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat label="Held now" value={taka(s.escrow.held)} href="/escrow" />
        <Stat label="Released to sellers" value={taka(s.escrow.released)} href="/escrow" />
        <Stat label="Returned to buyers" value={taka(s.escrow.refunded)} href="/escrow" />
      </div>
    </>
  );
}
