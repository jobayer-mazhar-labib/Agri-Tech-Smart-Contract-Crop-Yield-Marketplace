"use client";

/** Small shared building blocks so every page looks and behaves the same. */
import Link from "next/link";
import type { ApiError } from "@/lib/api";
import { percent } from "@/lib/format";
import type { Grade } from "@/lib/types";

type ButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "danger";
  busy?: boolean;
};

const BUTTON_STYLES = {
  primary: "bg-leaf-700 text-white hover:bg-leaf-800 disabled:bg-stone-300 disabled:text-stone-500",
  secondary: "border border-stone-300 bg-white text-stone-800 hover:bg-stone-50 disabled:text-stone-400",
  danger: "border border-red-300 bg-white text-red-700 hover:bg-red-50 disabled:text-stone-400",
};

export const buttonClass = (variant: keyof typeof BUTTON_STYLES = "primary") =>
  `inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition-colors disabled:cursor-not-allowed ${BUTTON_STYLES[variant]}`;

export function Button({ variant = "primary", busy = false, children, disabled, className = "", ...rest }: ButtonProps) {
  return (
    <button {...rest} disabled={disabled || busy} aria-busy={busy} className={`${buttonClass(variant)} ${className}`}>
      {busy && <Spinner small />}
      {children}
    </button>
  );
}

export function Spinner({ small = false }: { small?: boolean }) {
  const size = small ? "h-4 w-4 border-2" : "h-8 w-8 border-[3px]";
  return <span aria-hidden className={`inline-block animate-spin rounded-full border-current border-r-transparent ${size}`} />;
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div role="status" className="flex items-center justify-center gap-3 py-16 text-leaf-700">
      <Spinner />
      <span className="text-sm text-stone-600">{label}</span>
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: ApiError | { message: string }; onRetry?: () => void }) {
  return (
    <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-5 text-sm text-red-800">
      <p className="font-semibold">Something went wrong</p>
      <p className="mt-1">{error.message}</p>
      {onRetry && (
        <Button variant="secondary" className="mt-3" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  );
}

export function EmptyState({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-dashed border-stone-300 bg-white px-6 py-12 text-center">
      <p className="font-semibold text-stone-800">{title}</p>
      {children && <div className="mx-auto mt-2 max-w-md text-sm text-stone-600">{children}</div>}
    </div>
  );
}

export function Alert({ tone = "error", children }: { tone?: "error" | "success" | "info"; children: React.ReactNode }) {
  const tones = {
    error: "border-red-200 bg-red-50 text-red-800",
    success: "border-leaf-200 bg-leaf-50 text-leaf-800",
    info: "border-amber-200 bg-amber-50 text-amber-900",
  };
  return (
    <div role={tone === "error" ? "alert" : "status"} className={`rounded-lg border px-4 py-3 text-sm ${tones[tone]}`}>
      {children}
    </div>
  );
}

export function Card({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <div className={`rounded-xl border border-stone-200 bg-white ${className}`}>{children}</div>;
}

export function PageHeader({ title, subtitle, action }: { title: string; subtitle?: string; action?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-stone-900">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-stone-600">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

export function Stat({ label, value, hint, href }: { label: string; value: React.ReactNode; hint?: string; href?: string }) {
  const body = (
    <Card className={`h-full p-5 ${href ? "transition-colors hover:border-leaf-500" : ""}`}>
      <p className="text-sm text-stone-600">{label}</p>
      <p className="mt-1 text-2xl font-bold tabular-nums text-stone-900">{value}</p>
      {hint && <p className="mt-1 text-xs text-stone-500">{hint}</p>}
    </Card>
  );
  return href ? <Link href={href}>{body}</Link> : body;
}

const GRADE_STYLE: Record<string, string> = {
  A: "bg-leaf-100 text-leaf-800 ring-leaf-200",
  B: "bg-amber-100 text-amber-900 ring-amber-200",
  DISCARD: "bg-red-100 text-red-800 ring-red-200",
};

export function GradeBadge({ grade, confidence }: { grade: Grade | null; confidence?: number | null }) {
  if (!grade) return <Badge tone="neutral">Not graded</Badge>;
  const label = grade === "DISCARD" ? "Discard" : `Grade ${grade}`;
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${GRADE_STYLE[grade]}`}>
      {label}
      {confidence != null && <span className="font-normal opacity-80">· {percent(confidence)}</span>}
    </span>
  );
}

const BADGE_TONES = {
  neutral: "bg-stone-100 text-stone-700 ring-stone-200",
  green: "bg-leaf-100 text-leaf-800 ring-leaf-200",
  amber: "bg-amber-100 text-amber-900 ring-amber-200",
  red: "bg-red-100 text-red-800 ring-red-200",
  blue: "bg-sky-100 text-sky-800 ring-sky-200",
};

export function Badge({ tone = "neutral", children }: { tone?: keyof typeof BADGE_TONES; children: React.ReactNode }) {
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${BADGE_TONES[tone]}`}>
      {children}
    </span>
  );
}

const STATUS_TONE: Record<string, keyof typeof BADGE_TONES> = {
  placed: "blue", delivered: "amber", completed: "green", cancelled: "red",
  created: "neutral", awaiting_delivery: "blue", buyer_confirmed: "green", released: "green",
  pending: "amber", approved: "green", rejected: "red", suspended: "red",
  active: "green", sold_out: "neutral", withdrawn: "red", graded: "green", failed: "red",
};

export function StatusBadge({ status, label }: { status: string; label?: string }) {
  return <Badge tone={STATUS_TONE[status] ?? "neutral"}>{label ?? status.replaceAll("_", " ")}</Badge>;
}

const INPUT_CLASS =
  "w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm text-stone-900 placeholder:text-stone-400 focus:border-leaf-600";

export function Field({
  label, error, hint, children,
}: { label: string; error?: string; hint?: string; children: React.ReactNode }) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block font-medium text-stone-800">{label}</span>
      {children}
      {hint && !error && <span className="mt-1 block text-xs text-stone-500">{hint}</span>}
      {error && <span className="mt-1 block text-xs font-medium text-red-700">{error}</span>}
    </label>
  );
}

export function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={`${INPUT_CLASS} ${props.className ?? ""}`} />;
}

export function Select(props: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...props} className={`${INPUT_CLASS} ${props.className ?? ""}`} />;
}

export function Textarea(props: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...props} className={`${INPUT_CLASS} ${props.className ?? ""}`} />;
}

export function Pagination({
  page, pageSize, count, onPage,
}: { page: number; pageSize: number; count: number; onPage: (page: number) => void }) {
  const pages = Math.max(1, Math.ceil(count / pageSize));
  if (pages <= 1) return null;
  return (
    <nav aria-label="Pagination" className="mt-6 flex items-center justify-between text-sm">
      <Button variant="secondary" disabled={page <= 1} onClick={() => onPage(page - 1)}>
        Previous
      </Button>
      <span className="text-stone-600">
        Page {page} of {pages} · {count} results
      </span>
      <Button variant="secondary" disabled={page >= pages} onClick={() => onPage(page + 1)}>
        Next
      </Button>
    </nav>
  );
}

/** Responsive table wrapper: scrolls sideways on phones instead of breaking the layout. */
export function Table({ head, children }: { head: string[]; children: React.ReactNode }) {
  return (
    <Card className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-left text-sm">
        <thead className="border-b border-stone-200 bg-stone-50 text-xs uppercase tracking-wide text-stone-600">
          <tr>
            {head.map((title) => (
              <th key={title} scope="col" className="px-4 py-3 font-semibold">
                {title}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-stone-100">{children}</tbody>
      </table>
    </Card>
  );
}

export function SimulationNotice() {
  return (
    <Alert tone="info">
      <strong>Simulation.</strong> This escrow ledger is a classroom simulation. No real money is collected, held
      or paid out, and no payment gateway is connected.
    </Alert>
  );
}

export function CropPhoto({ src, alt, className = "" }: { src?: string; alt: string; className?: string }) {
  if (!src) {
    return (
      <div className={`flex items-center justify-center bg-leaf-50 text-xs text-leaf-700 ${className}`}>No photo</div>
    );
  }
  // Photos come from the Django media server, so the plain <img> tag is used on purpose.
  // eslint-disable-next-line @next/next/no-img-element
  return <img src={src} alt={alt} loading="lazy" className={`object-cover ${className}`} />;
}
