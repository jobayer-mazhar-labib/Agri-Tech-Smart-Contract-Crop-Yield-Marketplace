import type { EscrowState, OrderStatus } from "./types";

const money = new Intl.NumberFormat("en-BD", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const weight = new Intl.NumberFormat("en-BD", { maximumFractionDigits: 2 });

/** "5121.25" -> "৳ 5,121.25" (display only; never used for calculations sent to the server) */
export const taka = (value: string | number) => `৳ ${money.format(Number(value))}`;
export const kg = (value: string | number) => `${weight.format(Number(value))} kg`;
export const percent = (value: number) => `${Math.round(value * 100)}%`;

export const formatDate = (value: string) =>
  new Date(value.length === 10 ? `${value}T00:00:00` : value).toLocaleDateString("en-GB", {
    day: "numeric", month: "short", year: "numeric",
  });

export const formatDateTime = (value: string) =>
  new Date(value).toLocaleString("en-GB", {
    day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
  });

export const ORDER_STATUS_LABEL: Record<OrderStatus, string> = {
  placed: "Awaiting delivery",
  delivered: "Delivered, confirm receipt",
  completed: "Completed",
  cancelled: "Cancelled",
};

export const ESCROW_STATE_LABEL: Record<EscrowState, string> = {
  created: "Created",
  awaiting_delivery: "Funds held, awaiting delivery",
  delivered: "Delivered, awaiting buyer",
  buyer_confirmed: "Buyer confirmed",
  released: "Released to seller",
  cancelled: "Cancelled, returned to buyer",
};

export const ESCROW_ENTRY_LABEL: Record<string, string> = {
  open: "Escrow record opened",
  hold: "Simulated payment placed in escrow",
  delivery: "Delivery recorded",
  confirmation: "Buyer confirmed delivery",
  release: "Simulated funds released to seller",
  refund: "Simulated funds returned to buyer",
};
