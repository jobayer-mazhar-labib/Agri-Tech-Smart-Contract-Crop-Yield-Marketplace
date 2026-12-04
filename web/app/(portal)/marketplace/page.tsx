"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Button, Card, CropPhoto, EmptyState, ErrorState, Field, GradeBadge, Input, Loading, PageHeader, Pagination, Select } from "@/components/ui";
import { query, useApi } from "@/lib/api";
import { formatDate, kg, taka } from "@/lib/format";
import type { Facets, Listing, Paginated } from "@/lib/types";

const PAGE_SIZE = 12;
const NO_FILTERS = { search: "", crop_name: "", region: "", grade: "", min_price: "", max_price: "", ordering: "-published_at" };

export default function MarketplacePage() {
  const [filters, setFilters] = useState(NO_FILTERS);
  const [searchText, setSearchText] = useState("");
  const [page, setPage] = useState(1);
  const facets = useApi<Facets>("/marketplace/listings/facets/");

  // Wait until typing stops before searching, so we do not send a request per key press.
  useEffect(() => {
    const timer = setTimeout(() => {
      setFilters((current) => (current.search === searchText.trim() ? current : { ...current, search: searchText.trim() }));
      setPage(1);
    }, 350);
    return () => clearTimeout(timer);
  }, [searchText]);

  const priceRangeInvalid =
    filters.min_price !== "" && filters.max_price !== "" && Number(filters.min_price) > Number(filters.max_price);
  const listings = useApi<Paginated<Listing>>(
    priceRangeInvalid ? null : `/marketplace/listings/${query({ ...filters, page, page_size: PAGE_SIZE })}`,
  );

  const change = (key: keyof typeof NO_FILTERS) => (event: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    setFilters({ ...filters, [key]: event.target.value });
    setPage(1);
  };
  const filtersActive = JSON.stringify(filters) !== JSON.stringify(NO_FILTERS);
  const clear = () => { setFilters(NO_FILTERS); setSearchText(""); setPage(1); };

  return (
    <>
      <PageHeader title="Marketplace" subtitle="Graded crop batches from approved field agents." />

      <Card className="mb-6 p-4">
        <form role="search" onSubmit={(e) => e.preventDefault()} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Field label="Search">
            <Input type="search" placeholder="Crop or region" value={searchText} onChange={(e) => setSearchText(e.target.value)} />
          </Field>
          <Field label="Crop">
            <Select value={filters.crop_name} onChange={change("crop_name")}>
              <option value="">All crops</option>
              {facets.data?.crops.map((crop) => <option key={crop}>{crop}</option>)}
            </Select>
          </Field>
          <Field label="Region">
            <Select value={filters.region} onChange={change("region")}>
              <option value="">All regions</option>
              {facets.data?.regions.map((region) => <option key={region}>{region}</option>)}
            </Select>
          </Field>
          <Field label="Grade">
            <Select value={filters.grade} onChange={change("grade")}>
              <option value="">Any grade</option>
              <option value="A">Grade A</option>
              <option value="B">Grade B</option>
            </Select>
          </Field>
          <Field label="Min price (৳/kg)">
            <Input type="number" min="0" step="0.01" inputMode="decimal" value={filters.min_price} onChange={change("min_price")} />
          </Field>
          <Field label="Max price (৳/kg)" error={priceRangeInvalid ? "Must be at least the minimum price." : undefined}>
            <Input type="number" min="0" step="0.01" inputMode="decimal" value={filters.max_price} onChange={change("max_price")} />
          </Field>
          <Field label="Sort by">
            <Select value={filters.ordering} onChange={change("ordering")}>
              <option value="-published_at">Newest listing</option>
              <option value="price_per_kg">Price: low to high</option>
              <option value="-price_per_kg">Price: high to low</option>
              <option value="-harvest_date">Harvest date: newest</option>
              <option value="harvest_date">Harvest date: oldest</option>
            </Select>
          </Field>
          <div className="flex items-end">
            <Button type="button" variant="secondary" onClick={clear} disabled={!filtersActive && !searchText} className="w-full">
              Clear filters
            </Button>
          </div>
        </form>
      </Card>

      {priceRangeInvalid ? (
        <EmptyState title="Check the price range">The minimum price is higher than the maximum price.</EmptyState>
      ) : listings.loading ? (
        <Loading label="Loading listings…" />
      ) : listings.error ? (
        <ErrorState error={listings.error} onRetry={listings.reload} />
      ) : listings.data!.count === 0 ? (
        <EmptyState title={filtersActive ? "No listings match these filters" : "No listings yet"}>
          {filtersActive ? (
            <Button variant="secondary" onClick={clear}>Clear filters</Button>
          ) : (
            "Listings appear once an administrator publishes graded batches."
          )}
        </EmptyState>
      ) : (
        <>
          <p className="mb-3 text-sm text-stone-600" aria-live="polite">{listings.data!.count} listings</p>
          <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {listings.data!.results.map((listing) => (
              <li key={listing.id}>
                <Link href={`/marketplace/${listing.id}`} className="block h-full overflow-hidden rounded-xl border border-stone-200 bg-white transition-colors hover:border-leaf-500">
                  <CropPhoto src={listing.photos[0]?.image_url} alt={`${listing.crop_name} from ${listing.region}`} className="h-40 w-full" />
                  <div className="p-4">
                    <div className="flex items-start justify-between gap-2">
                      <h2 className="font-bold text-stone-900">{listing.crop_name}</h2>
                      <GradeBadge grade={listing.grade} confidence={listing.grade_confidence} />
                    </div>
                    <p className="text-sm text-stone-600">{listing.region} · harvested {formatDate(listing.harvest_date)}</p>
                    <div className="mt-4 flex items-end justify-between">
                      <p><span className="text-xl font-bold tabular-nums text-stone-900">{taka(listing.price_per_kg)}</span><span className="text-sm text-stone-600"> / kg</span></p>
                      <p className="text-sm text-stone-600">{kg(listing.available_quantity_kg)} available</p>
                    </div>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
          <Pagination page={page} pageSize={PAGE_SIZE} count={listings.data!.count} onPage={setPage} />
        </>
      )}
    </>
  );
}
