import { Clock, MapPin } from "lucide-react";
import { Order } from "../api";

const STAGE_LABELS: Record<string, string> = {
  PLACED: "Placed",
  ACCEPTED: "Accepted",
  PREPARING: "Preparing",
  OUT_FOR_DELIVERY: "On the way",
  DELIVERED: "Delivered",
};

interface Props {
  order: Order;
  onCancel?: (orderId: string) => void;
  cancelling?: boolean;
}

export function OrderCard({ order, onCancel, cancelling }: Props) {
  const isCancelled = order.status === "CANCELLED";
  return (
    <article className="card stack-sm" aria-label={`Order ${order.id}`}>
      <div className="row-between">
        <div>
          <h3 style={{ fontSize: "1.08rem" }}>{order.restaurant_name}</h3>
          <span className="muted">
            <code>{order.id}</code> · Placed {new Date(order.placed_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
          </span>
        </div>
        <div className="row-gap">
          <span
            className={`badge ${
              isCancelled
                ? "badge-danger"
                : order.status === "DELIVERED"
                ? "badge-veg"
                : "badge-warn"
            }`}
          >
            {order.status.replace(/_/g, " ")}
          </span>
          <strong className="tabular">Rs {order.total.toFixed(2)}</strong>
        </div>
      </div>

      <div className="muted" style={{ fontSize: "0.84rem" }}>
        {order.items.map((it) => `${it.quantity}x ${it.name}`).join(", ")}
      </div>

      <div className="row-gap muted" style={{ fontSize: "0.82rem" }}>
        <span className="row-gap" style={{ gap: "0.25rem" }}>
          <MapPin size={14} aria-hidden="true" /> {order.delivery_address}
        </span>
        {!isCancelled && (
          <span className="row-gap tabular" style={{ gap: "0.25rem" }}>
            <Clock size={14} aria-hidden="true" />
            {order.status === "DELIVERED" ? "Delivered" : `~${order.remaining_eta_minutes} min left`}
          </span>
        )}
      </div>

      {!isCancelled && (
        <div className="order-timeline" role="list" aria-label="Order status timeline">
          {order.timeline.map((step, i) => (
            <div
              key={step.stage}
              role="listitem"
              className={`stage-step ${step.completed ? "completed" : ""} ${step.active ? "active" : ""}`}
            >
              <span className="stage-dot">{step.completed ? "✓" : i + 1}</span>
              <span>{STAGE_LABELS[step.stage] || step.stage}</span>
            </div>
          ))}
        </div>
      )}

      {order.can_cancel && onCancel && (
        <div style={{ display: "flex", justifyContent: "flex-end", marginBlockStart: "0.35rem" }}>
          <button
            type="button"
            className="btn btn-danger btn-sm"
            onClick={() => onCancel(order.id)}
            disabled={cancelling}
          >
            {cancelling ? "Cancelling..." : "Cancel Order"}
          </button>
        </div>
      )}
    </article>
  );
}
