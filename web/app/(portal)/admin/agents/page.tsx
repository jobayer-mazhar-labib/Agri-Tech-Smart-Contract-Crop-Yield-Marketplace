"use client";

import { useState } from "react";
import { Alert, Button, EmptyState, ErrorState, Field, Loading, PageHeader, Pagination, Select, StatusBadge, Table } from "@/components/ui";
import { ApiError, api, query, useApi } from "@/lib/api";
import { formatDate } from "@/lib/format";
import type { Agent, Paginated } from "@/lib/types";

const PAGE_SIZE = 15;
// Which buttons to show for each status (same rules as the backend).
const ACTIONS: Record<string, { action: "approve" | "reject" | "suspend"; label: string; danger?: boolean }[]> = {
  pending: [{ action: "approve", label: "Approve" }, { action: "reject", label: "Reject", danger: true }],
  approved: [{ action: "suspend", label: "Suspend", danger: true }],
  rejected: [{ action: "approve", label: "Approve" }],
  suspended: [{ action: "approve", label: "Reinstate" }],
};

export default function AgentsPage() {
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const agents = useApi<Paginated<Agent>>(`/agents/${query({ approval_status: status, page, page_size: PAGE_SIZE })}`);

  async function review(agent: Agent, action: string) {
    setBusy(`${agent.id}:${action}`);
    setError("");
    try {
      await api(`/agents/${agent.id}/${action}/`, { method: "POST", body: {} });
    } catch (caught) {
      setError(`${agent.username}: ${(caught as ApiError).message}`);
    }
    setBusy("");
    agents.reload();
  }

  return (
    <>
      <PageHeader
        title="Field agents"
        subtitle="Only approved agents can register batches."
        action={
          <div className="w-48">
            <Field label="Status">
              <Select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
                <option value="">All</option>
                <option value="pending">Pending</option>
                <option value="approved">Approved</option>
                <option value="rejected">Rejected</option>
                <option value="suspended">Suspended</option>
              </Select>
            </Field>
          </div>
        }
      />
      {error && <div className="mb-4"><Alert>{error}</Alert></div>}
      {agents.loading ? <Loading /> : agents.error ? <ErrorState error={agents.error} onRetry={agents.reload} /> : agents.data!.count === 0 ? (
        <EmptyState title="No agents found">Agents appear here after they register in the mobile app.</EmptyState>
      ) : (
        <>
          <Table head={["Agent", "Region", "Contact", "Batches", "Registered", "Status", "Actions"]}>
            {agents.data!.results.map((agent) => (
              <tr key={agent.id}>
                <td className="px-4 py-3"><p className="font-semibold">{agent.full_name || agent.username}</p><p className="text-xs text-stone-500">@{agent.username}</p></td>
                <td className="px-4 py-3">{agent.region}</td>
                <td className="px-4 py-3 text-stone-600">{agent.phone || agent.email || "—"}</td>
                <td className="px-4 py-3 tabular-nums">{agent.batch_count}</td>
                <td className="px-4 py-3 text-stone-600">{formatDate(agent.date_joined)}</td>
                <td className="px-4 py-3"><StatusBadge status={agent.approval_status} /></td>
                <td className="px-4 py-3">
                  <div className="flex flex-wrap gap-2">
                    {ACTIONS[agent.approval_status].map(({ action, label, danger }) => (
                      <Button key={action} variant={danger ? "danger" : "primary"} className="!px-3 !py-1"
                        busy={busy === `${agent.id}:${action}`} disabled={busy !== ""} onClick={() => review(agent, action)}>
                        {label}
                      </Button>
                    ))}
                  </div>
                </td>
              </tr>
            ))}
          </Table>
          <Pagination page={page} pageSize={PAGE_SIZE} count={agents.data!.count} onPage={setPage} />
        </>
      )}
    </>
  );
}
