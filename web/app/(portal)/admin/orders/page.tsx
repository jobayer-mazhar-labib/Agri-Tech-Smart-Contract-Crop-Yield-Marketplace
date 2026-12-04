import { OrdersTable } from "@/components/OrdersTable";

export default function AdminOrdersPage() {
  return <OrdersTable title="Orders" subtitle="All buyer orders. Open one to record its delivery." detailBase="/admin/orders" showBuyer />;
}
