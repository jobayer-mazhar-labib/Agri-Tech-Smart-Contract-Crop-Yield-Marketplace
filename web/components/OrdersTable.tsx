"use client";

import Link from "next/link";
import { useState } from "react";
import { EmptyState, ErrorState, Field, Loading, PageHeader, Pagination, Select, StatusBadge, Table } from "@/components/ui";
import { query, useApi } from "@/lib/api";
import { ORDER_STATUS_LABEL, formatDate, kg, taka } from "@/lib/format";
import type { Order, Paginated } from "@/lib/types";

const PAGE_SIZE = 15;

/** Order history. Buyers get their own orders from the API, administrators get everyone's. */
export function OrdersTable({ title, subtitle, detailBase, showBuyer }: { title: string; subtitle: string; detailBase: string; showBuyer: boolean }) {
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const orders = useApi<Paginated<Order>>(`/orders/${query({ status, page, page_size: PAGE_SIZE })}`);

  return (
    <>
      <PageHeader
        title={title}
        subtitle={subtitle}
        action={
          <div className="w-56">
            <Field label="Status">
              <Select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
                <option value="">All orders</option>
                <option value="placed">Awaiting delivery</option>
                <option value="delivered">Delivered, to confirm</option>
                <option value="completed">Completed</option>
                <option value="cancelled">Cancelled</option>
              </Select>
            </Field>
          </div>
        }
      />
      {orders.loading ? <Loading /> : orders.error ? <ErrorState error={orders.error} onRetry={orders.reload} /> : orders.data!.count === 0 ? (
        <EmptyState title={status ? "No orders with this status" : "No orders yet"}>
          {!status && !showBuyer && <Link href="/marketplace" className="font-semibold text-leaf-700 underline">Browse the marketplace</Link>}
        </EmptyState>
      ) : (
        <>
          <Table head={["Order", ...(showBuyer ? ["Buyer"] : []), "Crop", "Quantity", "Total", "Status", "Escrow"]}>
            {orders.data!.results.map((order) => (
              <tr key={order.id}>
                <td className="px-4 py-3">
                  <Link href={`${detailBase}/${order.id}`} className="font-semibold text-leaf-700 underline">{order.order_code}</Link>
                  <p className="text-xs text-stone-500">{formatDate(order.placed_at)}</p>
                </td>
                {showBuyer && <td className="px-4 py-3">{order.buyer_name}</td>}
                <td className="px-4 py-3">{order.crop_name}<p className="text-xs text-stone-500">{order.region}</p></td>
                <td className="px-4 py-3 tabular-nums">{kg(order.quantity_kg)}</td>
                <td className="px-4 py-3 tabular-nums">{taka(order.total_amount)}</td>
                <td className="px-4 py-3"><StatusBadge status={order.status} label={ORDER_STATUS_LABEL[order.status]} /></td>
                <td className="px-4 py-3"><StatusBadge status={order.escrow_state} /></td>
              </tr>
            ))}
          </Table>
          <Pagination page={page} pageSize={PAGE_SIZE} count={orders.data!.count} onPage={setPage} />
        </>
      )}
    </>
  );
}
