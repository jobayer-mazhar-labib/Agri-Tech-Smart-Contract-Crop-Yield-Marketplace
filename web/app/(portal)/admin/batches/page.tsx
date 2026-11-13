"use client";

import { useState } from "react";
import { Alert, Button, CropPhoto, EmptyState, ErrorState, Field, GradeBadge, Loading, PageHeader, Pagination, Select, StatusBadge, Table } from "@/components/ui";
import { ApiError, api, query, useApi } from "@/lib/api";
import { formatDate, kg, taka } from "@/lib/format";
import type { Batch, Grade, Paginated } from "@/lib/types";

const PAGE_SIZE = 12;

/** All registered batches. Administrators publish graded ones to the marketplace here. */
export default function AdminBatchesPage() {
  const [listed, setListed] = useState("false");
  const [page, setPage] = useState(1);
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState<{ tone: "error" | "success"; text: string } | null>(null);
  const batches = useApi<Paginated<Batch>>(`/batches/${query({ is_listed: listed, page, page_size: PAGE_SIZE })}`);

  async function run(batch: Batch, path: string, body: unknown, done: string) {
    setBusy(batch.id);
    setMessage(null);
    try {
      await api(`/batches/${batch.id}/${path}/`, { method: "POST", body });
      setMessage({ tone: "success", text: `${batch.batch_code}: ${done}` });
    } catch (caught) {
      setMessage({ tone: "error", text: `${batch.batch_code}: ${(caught as ApiError).message}` });
    }
    setBusy("");
    batches.reload();
  }

  return (
    <>
      <PageHeader
        title="Crop batches"
        subtitle="Batches synced from the field-agent app."
        action={
          <div className="w-52">
            <Field label="Show">
              <Select value={listed} onChange={(e) => { setListed(e.target.value); setPage(1); }}>
                <option value="false">Not yet listed</option>
                <option value="true">On the marketplace</option>
                <option value="">All batches</option>
              </Select>
            </Field>
          </div>
        }
      />
      {message && <div className="mb-4"><Alert tone={message.tone}>{message.text}</Alert></div>}
      {batches.loading ? <Loading /> : batches.error ? <ErrorState error={batches.error} onRetry={batches.reload} /> : batches.data!.count === 0 ? (
        <EmptyState title="No batches here">New batches appear after a field agent syncs the mobile app.</EmptyState>
      ) : (
        <>
          <Table head={["Batch", "Agent", "Quantity", "Price", "Grade", "Marketplace", "Actions"]}>
            {batches.data!.results.map((batch) => {
              const canPublish = !batch.listing_id && (batch.grade === "A" || batch.grade === "B") && batch.photos.length > 0;
              return (
                <tr key={batch.id} className="align-top">
                  <td className="px-4 py-3">
                    <div className="flex gap-3">
                      <CropPhoto src={batch.photos[0]?.image_url} alt="" className="h-12 w-12 shrink-0 rounded-lg" />
                      <div>
                        <p className="font-semibold">{batch.crop_name}</p>
                        <p className="text-xs text-stone-500">{batch.batch_code}</p>
                        <p className="text-xs text-stone-500">{batch.region} · harvested {formatDate(batch.harvest_date)} · {batch.photos.length} photo(s)</p>
                      </div>
                    </div>
                  </td>
                  <td className="px-4 py-3">{batch.agent_name}</td>
                  <td className="px-4 py-3 tabular-nums">{kg(batch.quantity_kg)}</td>
                  <td className="px-4 py-3 tabular-nums">{taka(batch.price_per_kg)}</td>
                  <td className="px-4 py-3">
                    <GradeBadge grade={batch.grade} confidence={batch.grade_confidence} />
                    <p className="mt-1 text-xs text-stone-500">
                      {batch.gradings[0]?.source === "manual" ? "Manual grade"
                        : batch.grading_status === "failed" ? `AI failed: ${batch.gradings[0]?.error_message ?? ""}`
                        : batch.grading_status === "graded" ? `AI · ${batch.gradings[0]?.model_version ?? ""}`
                        : "Waiting for a grade"}
                    </p>
                  </td>
                  <td className="px-4 py-3">{batch.listing_status ? <StatusBadge status={batch.listing_status} /> : <span className="text-stone-500">Not listed</span>}</td>
                  <td className="px-4 py-3">
                    {batch.listing_id ? <span className="text-xs text-stone-500">Locked</span> : (
                      <div className="flex flex-col gap-2">
                        <Button className="!px-3 !py-1" disabled={!canPublish || busy !== ""} busy={busy === batch.id}
                          title={canPublish ? undefined : "Needs grade A or B and at least one photo"}
                          onClick={() => run(batch, "publish", undefined, "published to the marketplace.")}>
                          Publish
                        </Button>
                        <ManualGrade disabled={busy !== ""} onGrade={(grade) => run(batch, "manual-grade", { grade, note: "Set in admin portal" }, `graded ${grade} manually.`)} />
                      </div>
                    )}
                  </td>
                </tr>
              );
            })}
          </Table>
          <Pagination page={page} pageSize={PAGE_SIZE} count={batches.data!.count} onPage={setPage} />
          <p className="mt-4 text-xs text-stone-600">
            A manual grade overrides the AI result and is recorded as “manual” everywhere it is shown.
          </p>
        </>
      )}
    </>
  );
}

function ManualGrade({ disabled, onGrade }: { disabled: boolean; onGrade: (grade: Grade) => void }) {
  return (
    <Select aria-label="Set grade manually" value="" disabled={disabled} className="!py-1 text-xs"
      onChange={(e) => e.target.value && onGrade(e.target.value as Grade)}>
      <option value="">Grade manually…</option>
      <option value="A">Grade A</option>
      <option value="B">Grade B</option>
      <option value="DISCARD">Discard</option>
    </Select>
  );
}
