"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Loading } from "@/components/ui";
import { homeFor, useAuth } from "@/lib/auth";

const BUYER_LINKS = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/marketplace", label: "Marketplace" },
  { href: "/orders", label: "My orders" },
  { href: "/escrow", label: "Escrow" },
  { href: "/profile", label: "Profile" },
];

const ADMIN_LINKS = [
  { href: "/admin", label: "Dashboard" },
  { href: "/admin/agents", label: "Agents" },
  { href: "/admin/batches", label: "Batches" },
  { href: "/marketplace", label: "Marketplace" },
  { href: "/admin/orders", label: "Orders" },
  { href: "/escrow", label: "Escrow ledger" },
  { href: "/admin/analytics", label: "Analytics" },
  { href: "/admin/audit", label: "Audit trail" },
  { href: "/profile", label: "Profile" },
];

/**
 * Protected area. Three rules:
 *   1. not logged in            -> /login
 *   2. buyer opening /admin/... -> buyer dashboard
 *   3. admin opening a buyer-only page -> admin dashboard
 * This only hides pages. The real protection is on the server: the API
 * refuses requests the role is not allowed to make.
 */
export default function PortalLayout({ children }: { children: React.ReactNode }) {
  const { user, logout } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);

  const isAdminPage = pathname.startsWith("/admin");
  const isBuyerOnlyPage = pathname.startsWith("/dashboard") || pathname.startsWith("/orders");
  const allowed =
    !!user && (user.role === "admin" ? !isBuyerOnlyPage : user.role === "buyer" ? !isAdminPage : false);

  useEffect(() => {
    if (user === undefined) return;
    if (user === null) router.replace("/login");
    else if (!allowed) router.replace(homeFor(user));
  }, [user, allowed, router]);

  if (!user || !allowed) return <Loading />;

  const links = user.role === "admin" ? ADMIN_LINKS : BUYER_LINKS;
  const isActive = (href: string) =>
    href === "/admin" ? pathname === "/admin" : pathname === href || pathname.startsWith(`${href}/`);

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[15rem_1fr]">
      <header className="flex items-center justify-between bg-leaf-800 px-4 py-3 text-white lg:hidden">
        <span className="font-bold">Agri-Tech</span>
        <button
          type="button"
          aria-expanded={menuOpen}
          aria-controls="main-navigation"
          onClick={() => setMenuOpen(!menuOpen)}
          className="rounded-md border border-white/40 px-3 py-1 text-sm"
        >
          Menu
        </button>
      </header>

      <aside
        id="main-navigation"
        className={`${menuOpen ? "block" : "hidden"} bg-leaf-800 text-white lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col`}
      >
        <div className="hidden px-5 pb-2 pt-6 lg:block">
          <p className="text-lg font-bold tracking-tight">Agri-Tech</p>
          <p className="text-xs text-leaf-200">{user.role === "admin" ? "Administration" : "Buyer portal"}</p>
        </div>
        <nav aria-label="Main" className="flex-1 space-y-1 p-3">
          {links.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              onClick={() => setMenuOpen(false)}
              aria-current={isActive(link.href) ? "page" : undefined}
              className={`block rounded-lg px-3 py-2 text-sm font-medium ${
                isActive(link.href) ? "bg-white text-leaf-900" : "text-leaf-100 hover:bg-leaf-700"
              }`}
            >
              {link.label}
            </Link>
          ))}
        </nav>
        <div className="border-t border-leaf-700 p-4 text-sm">
          <p className="truncate font-semibold">{user.full_name || user.username}</p>
          <p className="truncate text-xs text-leaf-200">@{user.username}</p>
          <button
            type="button"
            onClick={() => {
              logout();
              router.replace("/login");
            }}
            className="mt-3 w-full rounded-lg border border-white/40 px-3 py-1.5 text-sm font-medium hover:bg-leaf-700"
          >
            Log out
          </button>
        </div>
      </aside>

      <main className="min-w-0 px-4 py-6 sm:px-8 sm:py-8">
        <div className="mx-auto max-w-6xl">{children}</div>
      </main>
    </div>
  );
}
