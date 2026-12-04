"use client";

import Link from "next/link";
import { useState } from "react";
import { EmptyState, ErrorState, Field, Loading, PageHeader, Pagination, Select, SimulationNotice, Stat, StatusBadge, Table } from "@/components/ui";
import { query, useApi } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { ESCROW_STATE_LABEL, formatDateTime, taka } from "@/lib/format";
import type { Analytics, EscrowAccount, Paginated } from "@/lib/types";

const PAGE_SIZE = 15;

export default function EscrowPage() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const [state, setState] = useState("");
  const [page, setPage] = useState(1);
  const accounts = useApi<Paginated<EscrowAccount>>(`/escrow/accounts/${query({ state, page, page_size: PAGE_SIZE })}`);
  const summary = useApi<Analytics>(isAdmin ? "/analytics/summary/" : null);
  const orderBase = isAdmin ? "/admin/orders" : "/orders";

  return (
    <>
      <PageHeader
        title={isAdmin ? "Escrow ledger" : "Escrow"}
        subtitle={isAdmin ? "Every simulated escrow record in the system." : "Simulated payments held for your orders."}
        action={
          <div className="w-64">
            <Field label="State">
              <Select value={state} onChange={(e) => { setState(e.target.value); setPage(1); }}>
                <option value="">All states</option>
                {Object.entries(ESCROW_STATE_LABEL).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </Select>
            </Field>
          </div>
        }
      />
      <div className="mb-6"><SimulationNotice /></div>

      {isAdmin && summary.data && (
        <div className="mb-6 grid gap-4 sm:grid-cols-3">
          <Stat label="Held now" value={taka(summary.data.escrow.held)} />
          <Stat label="Released to sellers" value={taka(summary.data.escrow.released)} />
          <Stat label="Returned to buyers" value={taka(summary.data.escrow.refunded)} />
        </div>
      )}

      {accounts.loading ? <Loading /> : accounts.error ? <ErrorState error={accounts.error} onRetry={accounts.reload} /> : accounts.data!.count === 0 ? (
        <EmptyState title="No escrow records">An escrow record is created automatically with every order.</EmptyState>
      ) : (
        <>
          <Table head={["Order", ...(isAdmin ? ["Buyer"] : []), "Order value", "Held now", "State", "Last change", "Entries"]}>
            {accounts.data!.results.map((account) => (
              <tr key={account.id}>
                <td className="px-4 py-3">
                  <Link href={`${orderBase}/${account.order_id}`} className="font-semibold text-leaf-700 underline">{account.order_code}</Link>
                  <p className="text-xs text-stone-500">{account.crop_name}</p>
                </td>
                {isAdmin && <td className="px-4 py-3">{account.buyer_name}</td>}
                <td className="px-4 py-3 tabular-nums">{taka(account.amount)}</td>
                <td className="px-4 py-3 tabular-nums">{taka(account.held_amount)}</td>
                <td className="px-4 py-3"><StatusBadge status={account.state} label={ESCROW_STATE_LABEL[account.state]} /></td>
                <td className="px-4 py-3 text-stone-600">{formatDateTime(account.updated_at)}</td>
                <td className="px-4 py-3 tabular-nums">{account.entries.length}</td>
              </tr>
            ))}
          </Table>
          <Pagination page={page} pageSize={PAGE_SIZE} count={accounts.data!.count} onPage={setPage} />
        </>
      )}
    </>
  );
}
