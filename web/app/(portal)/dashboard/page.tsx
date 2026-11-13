"use client";

import Link from "next/link";
import { EmptyState, ErrorState, GradeBadge, Loading, PageHeader, Stat, StatusBadge, Table, buttonClass } from "@/components/ui";
import { useApi } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { ORDER_STATUS_LABEL, formatDate, kg, taka } from "@/lib/format";
import type { EscrowAccount, Listing, Order, Paginated } from "@/lib/types";

export default function BuyerDashboard() {
  const { user } = useAuth();
  const orders = useApi<Paginated<Order>>("/orders/?page_size=100");
  const held = useApi<Paginated<EscrowAccount>>("/escrow/accounts/?page_size=100");
  const latest = useApi<Paginated<Listing>>("/marketplace/listings/?page_size=4");

  if (orders.loading || held.loading || latest.loading) return <Loading />;
  const failed = orders.error ?? held.error ?? latest.error;
  if (failed) return <ErrorState error={failed} onRetry={() => { orders.reload(); held.reload(); latest.reload(); }} />;

  const all = orders.data!.results;
  const toConfirm = all.filter((o) => o.status === "delivered");
  const inEscrow = held.data!.results.reduce((sum, account) => sum + Number(account.held_amount), 0);

  return (
    <>
      <PageHeader
        title={`Welcome, ${user?.full_name || user?.username}`}
        subtitle="Your orders and the newest listings."
        action={<Link href="/marketplace" className={buttonClass()}>Browse marketplace</Link>}
      />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Orders placed" value={orders.data!.count} href="/orders" />
        <Stat label="Awaiting delivery" value={all.filter((o) => o.status === "placed").length} href="/orders" />
        <Stat label="Waiting for your confirmation" value={toConfirm.length} href="/orders" />
        <Stat label="Held in escrow (simulated)" value={taka(inEscrow)} href="/escrow" />
      </div>

      <h2 className="mb-3 mt-10 text-lg font-bold text-stone-900">Recent orders</h2>
      {all.length === 0 ? (
        <EmptyState title="No orders yet">Find a batch in the marketplace and place your first bulk order.</EmptyState>
      ) : (
        <Table head={["Order", "Crop", "Quantity", "Total", "Status"]}>
          {all.slice(0, 5).map((order) => (
            <tr key={order.id}>
              <td className="px-4 py-3">
                <Link href={`/orders/${order.id}`} className="font-semibold text-leaf-700 underline">{order.order_code}</Link>
                <p className="text-xs text-stone-500">{formatDate(order.placed_at)}</p>
              </td>
              <td className="px-4 py-3">{order.crop_name}</td>
              <td className="px-4 py-3 tabular-nums">{kg(order.quantity_kg)}</td>
              <td className="px-4 py-3 tabular-nums">{taka(order.total_amount)}</td>
              <td className="px-4 py-3"><StatusBadge status={order.status} label={ORDER_STATUS_LABEL[order.status]} /></td>
            </tr>
          ))}
        </Table>
      )}

      <h2 className="mb-3 mt-10 text-lg font-bold text-stone-900">New on the marketplace</h2>
      {latest.data!.results.length === 0 ? (
        <EmptyState title="No listings right now">Listings appear here once an administrator publishes graded batches.</EmptyState>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {latest.data!.results.map((listing) => (
            <Link key={listing.id} href={`/marketplace/${listing.id}`} className="rounded-xl border border-stone-200 bg-white p-4 hover:border-leaf-500">
              <div className="flex items-start justify-between gap-2">
                <p className="font-semibold text-stone-900">{listing.crop_name}</p>
                <GradeBadge grade={listing.grade} />
              </div>
              <p className="text-sm text-stone-600">{listing.region}</p>
              <p className="mt-3 text-sm"><span className="font-bold tabular-nums">{taka(listing.price_per_kg)}</span> / kg</p>
              <p className="text-xs text-stone-500">{kg(listing.available_quantity_kg)} available</p>
            </Link>
          ))}
        </div>
      )}
    </>
  );
}
