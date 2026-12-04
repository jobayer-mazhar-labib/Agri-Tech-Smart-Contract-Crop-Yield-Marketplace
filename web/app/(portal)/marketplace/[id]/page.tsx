"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { Alert, Button, Card, CropPhoto, ErrorState, Field, GradeBadge, Input, Loading, StatusBadge, Textarea } from "@/components/ui";
import { ApiError, api, useApi } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, kg, taka } from "@/lib/format";
import type { Listing, Order } from "@/lib/types";

export default function ListingDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuth();
  const listing = useApi<Listing>(`/marketplace/listings/${id}/`);
  const [photoIndex, setPhotoIndex] = useState(0);

  if (listing.loading) return <Loading />;
  if (listing.error) {
    return listing.error.status === 404 ? (
      <ErrorState error={{ message: "This listing does not exist or is no longer available." }} />
    ) : (
      <ErrorState error={listing.error} onRetry={listing.reload} />
    );
  }
  const item = listing.data!;
  const photo = item.photos[Math.min(photoIndex, item.photos.length - 1)];

  return (
    <>
      <Link href="/marketplace" className="text-sm font-medium text-leaf-700 underline">← Back to marketplace</Link>
      <div className="mt-4 grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <div>
          <Card className="overflow-hidden">
            <CropPhoto src={photo?.image_url} alt={`${item.crop_name} batch ${item.batch_code}`} className="h-72 w-full sm:h-96" />
            {item.photos.length > 1 && (
              <div className="flex gap-2 overflow-x-auto p-3">
                {item.photos.map((p, index) => (
                  <button key={p.id} type="button" onClick={() => setPhotoIndex(index)} aria-label={`Show photo ${index + 1}`}
                    className={`shrink-0 overflow-hidden rounded-lg border-2 ${index === photoIndex ? "border-leaf-600" : "border-transparent"}`}>
                    <CropPhoto src={p.image_url} alt="" className="h-16 w-20" />
                  </button>
                ))}
              </div>
            )}
          </Card>

          <Card className="mt-6 p-5">
            <h2 className="font-bold text-stone-900">Batch details</h2>
            <dl className="mt-3 grid grid-cols-2 gap-x-6 gap-y-3 text-sm sm:grid-cols-3">
              <Detail label="Batch ID" value={item.batch_code} />
              <Detail label="Harvest date" value={formatDate(item.harvest_date)} />
              <Detail label="Origin" value={item.region} />
              <Detail label="Field agent" value={item.agent_name} />
              <Detail label="Total batch size" value={kg(item.total_quantity_kg)} />
              <Detail label="Listed on" value={formatDate(item.published_at)} />
              <Detail
                label="GPS"
                value={item.latitude && item.longitude ? (
                  <a className="text-leaf-700 underline" target="_blank" rel="noreferrer"
                    href={`https://www.openstreetmap.org/?mlat=${item.latitude}&mlon=${item.longitude}#map=13/${item.latitude}/${item.longitude}`}>
                    {Number(item.latitude).toFixed(4)}, {Number(item.longitude).toFixed(4)}
                  </a>
                ) : "Not recorded"}
              />
            </dl>
            {item.notes && <p className="mt-4 border-t border-stone-100 pt-3 text-sm text-stone-700">{item.notes}</p>}
          </Card>

          <Card className="mt-6 p-5 text-sm">
            <h2 className="font-bold text-stone-900">About the grade</h2>
            <p className="mt-2 text-stone-700">
              {item.grade_source === "manual"
                ? "This grade was entered manually by an administrator. It is not an AI prediction."
                : "This grade comes from an image model that classifies leaf health in the batch photos. The percentage is the model's confidence in its own prediction."}
            </p>
            <p className="mt-2 text-stone-600">
              A leaf-health grade is a screening aid. It does not certify the quality of the harvested produce; inspect
              the goods on delivery before you confirm.
            </p>
          </Card>
        </div>

        <div>
          <Card className="p-5 lg:sticky lg:top-6">
            <div className="flex items-start justify-between gap-3">
              <h1 className="text-2xl font-bold tracking-tight text-stone-900">{item.crop_name}</h1>
              <GradeBadge grade={item.grade} confidence={item.grade_confidence} />
            </div>
            <p className="mt-1 text-sm text-stone-600">{item.region}</p>
            <p className="mt-4"><span className="text-3xl font-bold tabular-nums">{taka(item.price_per_kg)}</span><span className="text-stone-600"> / kg</span></p>
            <p className="mt-1 text-sm text-stone-600">{kg(item.available_quantity_kg)} available</p>

            <div className="mt-5 border-t border-stone-100 pt-5">
              {item.status !== "active" ? (
                <div className="flex items-center gap-2 text-sm text-stone-700">
                  <StatusBadge status={item.status} /> This listing cannot be ordered.
                </div>
              ) : user?.role === "buyer" ? (
                <OrderForm listing={item} onStockChanged={listing.reload} />
              ) : (
                <p className="text-sm text-stone-600">Only buyer accounts can place orders.</p>
              )}
            </div>
          </Card>
        </div>
      </div>
    </>
  );
}

function Detail({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-stone-500">{label}</dt>
      <dd className="font-medium text-stone-900">{value}</dd>
    </div>
  );
}

function OrderForm({ listing, onStockChanged }: { listing: Listing; onStockChanged: () => void }) {
  const router = useRouter();
  const [quantity, setQuantity] = useState("");
  const [address, setAddress] = useState("");
  const [note, setNote] = useState("");
  const [reviewing, setReviewing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  // One key per form: if the confirm request is sent twice, the server creates only one order.
  const [idempotencyKey] = useState(() => crypto.randomUUID());

  const amount = Number(quantity);
  const available = Number(listing.available_quantity_kg);
  // Shown for convenience only. The server recalculates the real total.
  const estimate = Number.isFinite(amount) && amount > 0 ? amount * Number(listing.price_per_kg) : 0;

  function review(event: React.FormEvent) {
    event.preventDefault();
    const problems: Record<string, string> = {};
    if (!quantity || !Number.isFinite(amount) || amount <= 0) problems.quantity_kg = "Enter a quantity greater than 0.";
    else if (!/^\d+(\.\d{1,2})?$/.test(quantity)) problems.quantity_kg = "Use at most 2 decimal places.";
    else if (amount > available) problems.quantity_kg = `Only ${kg(available)} is available.`;
    if (address.trim().length < 5) problems.delivery_address = "Enter the full delivery address.";
    setErrors(problems);
    if (!Object.keys(problems).length) setReviewing(true);
  }

  async function confirm() {
    setBusy(true);
    setErrors({});
    try {
      const order = await api<Order>("/orders/", {
        method: "POST",
        body: {
          listing_id: listing.id, quantity_kg: quantity, delivery_address: address.trim(),
          note: note.trim(), idempotency_key: idempotencyKey,
        },
      });
      router.push(`/orders/${order.id}`);
    } catch (caught) {
      const apiError = caught as ApiError;
      const fromServer: Record<string, string> = {};
      for (const [field, messages] of Object.entries(apiError.details ?? {})) fromServer[field] = messages.join(" ");
      setErrors(Object.keys(fromServer).length ? fromServer : { form: apiError.message });
      setReviewing(false);
      setBusy(false);
      onStockChanged(); // someone else may have bought stock in the meantime
    }
  }

  if (reviewing) {
    return (
      <div>
        <h2 className="font-bold text-stone-900">Check your order</h2>
        <dl className="mt-3 space-y-2 text-sm">
          <Row label="Crop" value={`${listing.crop_name} (${listing.batch_code})`} />
          <Row label="Quantity" value={kg(amount)} />
          <Row label="Price" value={`${taka(listing.price_per_kg)} / kg`} />
          <Row label="Deliver to" value={address.trim()} />
          <div className="flex justify-between border-t border-stone-200 pt-2 text-base font-bold">
            <dt>Estimated total</dt>
            <dd className="tabular-nums">{taka(estimate)}</dd>
          </div>
        </dl>
        <p className="mt-3 text-xs text-stone-600">
          The server calculates the final total. Payment is simulated: no real money is charged.
        </p>
        <div className="mt-4 flex gap-3">
          <Button variant="secondary" onClick={() => setReviewing(false)} disabled={busy}>Edit</Button>
          <Button onClick={confirm} busy={busy} className="flex-1">Place order</Button>
        </div>
      </div>
    );
  }

  return (
    <form onSubmit={review} className="space-y-4" noValidate>
      <h2 className="font-bold text-stone-900">Place a bulk order</h2>
      {errors.form && <Alert>{errors.form}</Alert>}
      <Field label="Quantity (kg)" error={errors.quantity_kg} hint={`Up to ${kg(available)}`}>
        <Input type="number" inputMode="decimal" min="0.01" step="0.01" max={listing.available_quantity_kg}
          value={quantity} onChange={(e) => setQuantity(e.target.value)} />
      </Field>
      <Field label="Delivery address" error={errors.delivery_address}>
        <Textarea rows={2} maxLength={255} value={address} onChange={(e) => setAddress(e.target.value)} />
      </Field>
      <Field label="Note to seller (optional)" error={errors.note}>
        <Input maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
      </Field>
      <div className="flex items-center justify-between text-sm">
        <span className="text-stone-600">Estimated total</span>
        <span className="text-lg font-bold tabular-nums">{taka(estimate)}</span>
      </div>
      <Button type="submit" className="w-full">Review order</Button>
    </form>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-4">
      <dt className="text-stone-600">{label}</dt>
      <dd className="text-right font-medium text-stone-900">{value}</dd>
    </div>
  );
}
