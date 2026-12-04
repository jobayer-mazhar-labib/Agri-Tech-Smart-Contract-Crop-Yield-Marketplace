import { OrdersTable } from "@/components/OrdersTable";

export default function MyOrdersPage() {
  return <OrdersTable title="My orders" subtitle="Track deliveries and confirm receipt." detailBase="/orders" showBuyer={false} />;
}
