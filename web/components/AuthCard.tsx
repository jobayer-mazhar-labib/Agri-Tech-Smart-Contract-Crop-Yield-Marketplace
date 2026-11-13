export function AuthCard({ title, subtitle, children }: { title: string; subtitle: string; children: React.ReactNode }) {
  return (
    <main className="grid min-h-screen lg:grid-cols-2">
      <section className="hidden flex-col justify-between bg-leaf-800 p-12 text-white lg:flex">
        <p className="text-lg font-bold tracking-tight">Agri-Tech Marketplace</p>
        <div>
          <p className="max-w-md text-3xl font-bold leading-tight">
            Graded crop batches, straight from the field to wholesale buyers.
          </p>
          <ul className="mt-6 space-y-2 text-sm text-leaf-100">
            <li>Batches registered by approved field agents, with photos and GPS origin</li>
            <li>Leaf-health grade (A / B) shown with its confidence on every listing</li>
            <li>Bulk orders tracked through a simulated escrow ledger</li>
          </ul>
        </div>
        <p className="text-xs text-leaf-200">CSE 299 project · North South University</p>
      </section>
      <section className="flex items-center justify-center p-6">
        <div className="w-full max-w-sm">
          <p className="mb-8 text-lg font-bold text-leaf-800 lg:hidden">Agri-Tech Marketplace</p>
          <h1 className="text-2xl font-bold tracking-tight text-stone-900">{title}</h1>
          <p className="mt-1 text-sm text-stone-600">{subtitle}</p>
          <div className="mt-6">{children}</div>
        </div>
      </section>
    </main>
  );
}
