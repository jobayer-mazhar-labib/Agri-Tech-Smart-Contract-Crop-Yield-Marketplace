// Types copied from docs/API_CONTRACT.md. If the contract changes, change these.

export type Role = "admin" | "buyer" | "agent";
export type Grade = "A" | "B" | "DISCARD";
export type ApprovalStatus = "pending" | "approved" | "rejected" | "suspended";
export type OrderStatus = "placed" | "delivered" | "completed" | "cancelled";
export type EscrowState =
  | "created" | "awaiting_delivery" | "delivered" | "buyer_confirmed" | "released" | "cancelled";

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface User {
  id: number;
  username: string;
  email: string;
  full_name: string;
  phone: string;
  organization: string;
  role: Role;
  agent_profile: { region: string; approval_status: ApprovalStatus } | null;
  date_joined: string;
}

export interface LoginResponse {
  access: string;
  refresh: string;
  user: User;
}

export interface Photo {
  id: string;
  image_url: string;
  captured_at: string | null;
  created_at: string;
}

export interface GradingEntry {
  id: number;
  photo_id: string | null;
  source: "model" | "manual";
  status: "success" | "failed";
  predicted_class: string;
  grade: Grade | null;
  confidence: number | null;
  model_version: string;
  error_message: string;
  note: string;
  created_at: string;
}

export interface Batch {
  id: string;
  batch_code: string;
  agent_id: number;
  agent_name: string;
  crop_name: string;
  quantity_kg: string;
  price_per_kg: string;
  harvest_date: string;
  latitude: string | null;
  longitude: string | null;
  region: string;
  notes: string;
  grade: Grade | null;
  grade_confidence: number | null;
  grading_status: "pending" | "graded" | "failed";
  photos: Photo[];
  gradings: GradingEntry[];
  listing_id: string | null;
  listing_status: string | null;
  created_at: string;
}

export interface Listing {
  id: string;
  status: "active" | "sold_out" | "withdrawn";
  batch_id: string;
  batch_code: string;
  crop_name: string;
  region: string;
  harvest_date: string;
  grade: Grade;
  grade_confidence: number | null;
  grade_source: "model" | "manual";
  price_per_kg: string;
  available_quantity_kg: string;
  total_quantity_kg: string;
  latitude: string | null;
  longitude: string | null;
  agent_name: string;
  notes: string;
  photos: Photo[];
  published_at: string;
}

export interface Facets {
  crops: string[];
  regions: string[];
  grades: string[];
  min_price: string | null;
  max_price: string | null;
}

export interface Order {
  id: string;
  order_code: string;
  status: OrderStatus;
  listing_id: string;
  batch_code: string;
  crop_name: string;
  region: string;
  grade: Grade;
  buyer_id: number;
  buyer_name: string;
  quantity_kg: string;
  unit_price: string;
  total_amount: string;
  delivery_address: string;
  note: string;
  escrow_id: string;
  escrow_state: EscrowState;
  placed_at: string;
  delivered_at: string | null;
  completed_at: string | null;
  cancelled_at: string | null;
}

export interface EscrowEntry {
  id: number;
  entry_type: "open" | "hold" | "delivery" | "confirmation" | "release" | "refund";
  from_state: string;
  to_state: EscrowState;
  amount: string;
  actor_name: string;
  note: string;
  audit_sequence: number;
  created_at: string;
}

export interface EscrowAccount {
  id: string;
  order_id: string;
  order_code: string;
  order_status: OrderStatus;
  buyer_name: string;
  crop_name: string;
  amount: string;
  held_amount: string;
  currency: string;
  state: EscrowState;
  is_simulated: boolean;
  entries: EscrowEntry[];
  created_at: string;
  updated_at: string;
}

export interface Agent {
  id: number;
  username: string;
  email: string;
  full_name: string;
  phone: string;
  region: string;
  approval_status: ApprovalStatus;
  review_note: string;
  reviewed_at: string | null;
  batch_count: number;
  date_joined: string;
}

export interface AuditLog {
  sequence: number;
  timestamp: string;
  actor_username: string;
  action: string;
  entity_type: string;
  entity_id: string;
  payload: Record<string, unknown>;
  prev_hash: string;
  hash: string;
}

export interface AuditVerify {
  valid: boolean;
  checked: number;
  first_invalid_sequence: number | null;
  problem: string | null;
}

export interface Analytics {
  users: { total: number; buyers: number; agents: number; admins: number };
  agents_by_status: Record<ApprovalStatus, number>;
  batches: { total: number; by_grade: { A: number; B: number; DISCARD: number; ungraded: number } };
  listings: { total: number; active: number; sold_out: number; withdrawn: number };
  orders: { total: number; pending: number; by_status: Record<OrderStatus, number>; total_value: string };
  escrow: {
    is_simulated: boolean; currency: string; by_state: Record<EscrowState, number>;
    held: string; released: string; refunded: string;
  };
  by_crop: { crop_name: string; batches: number; quantity_kg: string }[];
  by_region: { region: string; batches: number; quantity_kg: string }[];
  sales_by_crop: { crop_name: string; orders: number; quantity_kg: string; value: string }[];
}
