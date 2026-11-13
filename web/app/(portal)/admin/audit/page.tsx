"use client";

import { useState } from "react";
import { Alert, Button, EmptyState, ErrorState, Field, Input, Loading, PageHeader, Pagination, Table } from "@/components/ui";
import { ApiError, api, query, useApi } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { AuditLog, AuditVerify, Paginated } from "@/lib/types";

const PAGE_SIZE = 25;

export default function AuditPage() {
  const [search, setSearch] = useState("");
  const [applied, setApplied] = useState("");
  const [page, setPage] = useState(1);
  const [check, setCheck] = useState<AuditVerify | null>(null);
  const [checkError, setCheckError] = useState("");
  const [checking, setChecking] = useState(false);
  const logs = useApi<Paginated<AuditLog>>(`/audit/logs/${query({ search: applied, page, page_size: PAGE_SIZE })}`);

  async function verify() {
    setChecking(true);
    setCheckError("");
    try {
      setCheck(await api<AuditVerify>("/audit/logs/verify/"));
    } catch (caught) {
      setCheckError((caught as ApiError).message);
    }
    setChecking(false);
  }

  return (
    <>
      <PageHeader
        title="Audit trail"
        subtitle="Append-only record of every important action. Each record stores the hash of the one before it."
        action={<Button onClick={verify} busy={checking}>Verify chain</Button>}
      />
      <div className="mb-4 space-y-3">
        {checkError && <Alert>{checkError}</Alert>}
        {check && (check.valid ? (
          <Alert tone="success">Chain intact: all {check.checked} records were re-hashed and every link matches.</Alert>
        ) : (
          <Alert>Chain broken at record #{check.first_invalid_sequence} ({check.problem?.replaceAll("_", " ")}). Records up to #{check.checked} are consistent.</Alert>
        ))}
        <p className="text-xs text-stone-600">
          This is tamper-evidence inside one database (SHA-256 hash chain). It is not a blockchain.
        </p>
      </div>

      <form className="mb-4 flex max-w-md items-end gap-3" onSubmit={(e) => { e.preventDefault(); setApplied(search.trim()); setPage(1); }}>
        <div className="flex-1">
          <Field label="Search action, entity ID or user">
            <Input type="search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="e.g. order.placed" />
          </Field>
        </div>
        <Button type="submit" variant="secondary">Search</Button>
      </form>

      {logs.loading ? <Loading /> : logs.error ? <ErrorState error={logs.error} onRetry={logs.reload} /> : logs.data!.count === 0 ? (
        <EmptyState title="No audit records found" />
      ) : (
        <>
          <Table head={["#", "Time", "Action", "Entity", "By", "Hash"]}>
            {logs.data!.results.map((log) => (
              <tr key={log.sequence}>
                <td className="px-4 py-3 tabular-nums">{log.sequence}</td>
                <td className="whitespace-nowrap px-4 py-3 text-stone-600">{formatDateTime(log.timestamp)}</td>
                <td className="px-4 py-3 font-medium">{log.action}</td>
                <td className="px-4 py-3 text-stone-600">{log.entity_type} <span className="font-mono text-xs">{log.entity_id.slice(0, 8)}</span></td>
                <td className="px-4 py-3">{log.actor_username || "system"}</td>
                <td className="px-4 py-3 font-mono text-xs text-stone-600" title={`hash ${log.hash}\nprevious ${log.prev_hash}`}>{log.hash.slice(0, 12)}…</td>
              </tr>
            ))}
          </Table>
          <Pagination page={page} pageSize={PAGE_SIZE} count={logs.data!.count} onPage={setPage} />
        </>
      )}
    </>
  );
}
