"use client";

import { Card, EmptyState, ErrorState, Loading, PageHeader } from "@/components/ui";
import { useApi } from "@/lib/api";
import { kg, taka } from "@/lib/format";
import type { Analytics } from "@/lib/types";

interface Bar { label: string; value: number; display: string; note?: string }

/** Horizontal bar chart drawn with plain HTML, with every value written out. */
function BarList({ title, bars, empty }: { title: string; bars: Bar[]; empty: string }) {
  const max = Math.max(...bars.map((bar) => bar.value), 0);
  return (
    <Card className="p-5">
      <h2 className="font-bold text-stone-900">{title}</h2>
      {max === 0 ? <p className="mt-3 text-sm text-stone-600">{empty}</p> : (
        <ul className="mt-4 space-y-3">
          {bars.map((bar) => (
            <li key={bar.label} className="text-sm">
              <div className="flex justify-between gap-3">
                <span className="font-medium text-stone-800">{bar.label}</span>
                <span className="tabular-nums text-stone-700">{bar.display}{bar.note && <span className="text-stone-500"> · {bar.note}</span>}</span>
              </div>
              <div className="mt-1 h-2 rounded-full bg-stone-100" aria-hidden>
                <div className="h-2 rounded-full bg-leaf-600" style={{ width: `${Math.max(2, (bar.value / max) * 100)}%` }} />
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export default function AnalyticsPage() {
  const summary = useApi<Analytics>("/analytics/summary/");
  if (summary.loading) return <Loading />;
  if (summary.error) return <ErrorState error={summary.error} onRetry={summary.reload} />;
  const s = summary.data!;
  if (s.batches.total === 0) {
    return (<><PageHeader title="Analytics" /><EmptyState title="Nothing to analyse yet">Charts appear once batches are registered.</EmptyState></>);
  }
  const count = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
  const batchCount = (n: number) => `${n} ${n === 1 ? "batch" : "batches"}`;

  return (
    <>
      <PageHeader title="Analytics" subtitle="Computed live from registered batches and orders." />
      <div className="grid gap-6 lg:grid-cols-2">
        <BarList title="Registered quantity by crop" empty="No batches."
          bars={s.by_crop.map((r) => ({ label: r.crop_name, value: Number(r.quantity_kg), display: kg(r.quantity_kg), note: batchCount(r.batches) }))} />
        <BarList title="Registered quantity by region" empty="No batches."
          bars={s.by_region.map((r) => ({ label: r.region, value: Number(r.quantity_kg), display: kg(r.quantity_kg), note: batchCount(r.batches) }))} />
        <BarList title="Sales value by crop (excluding cancelled orders)" empty="No orders yet."
          bars={s.sales_by_crop.map((r) => ({ label: r.crop_name, value: Number(r.value), display: taka(r.value), note: `${kg(r.quantity_kg)} in ${count(r.orders, "order")}` }))} />
        <BarList title="Batches by grade" empty="No batches."
          bars={[
            { label: "Grade A", value: s.batches.by_grade.A, display: String(s.batches.by_grade.A) },
            { label: "Grade B", value: s.batches.by_grade.B, display: String(s.batches.by_grade.B) },
            { label: "Discard", value: s.batches.by_grade.DISCARD, display: String(s.batches.by_grade.DISCARD) },
            { label: "Not graded", value: s.batches.by_grade.ungraded, display: String(s.batches.by_grade.ungraded) },
          ]} />
        <BarList title="Orders by status" empty="No orders yet."
          bars={[
            { label: "Awaiting delivery", value: s.orders.by_status.placed, display: String(s.orders.by_status.placed) },
            { label: "Delivered, awaiting buyer", value: s.orders.by_status.delivered, display: String(s.orders.by_status.delivered) },
            { label: "Completed", value: s.orders.by_status.completed, display: String(s.orders.by_status.completed) },
            { label: "Cancelled", value: s.orders.by_status.cancelled, display: String(s.orders.by_status.cancelled) },
          ]} />
        <BarList title="Simulated escrow by outcome" empty="No escrow records yet."
          bars={[
            { label: "Held now", value: Number(s.escrow.held), display: taka(s.escrow.held) },
            { label: "Released to sellers", value: Number(s.escrow.released), display: taka(s.escrow.released) },
            { label: "Returned to buyers", value: Number(s.escrow.refunded), display: taka(s.escrow.refunded) },
          ]} />
      </div>
    </>
  );
}
