from dataclasses import dataclass, field
from typing import Any

COLD_CHAIN_CATEGORIES = {"refrigerated", "cold_chain", "frozen", "chilled"}
HAZMAT_CATEGORIES = {"hazmat", "dangerous_goods", "flammable", "lithium_battery", "corrosive"}

@dataclass
class OrderItem:
    sku: str
    category: str = "ambient"
    weight_kg: float = 0.0
    volume_liters: float = 0.0
    temp_validated: bool = False
    hazmat_approved: bool = False

@dataclass
class Order:
    order_id: str
    items: list[OrderItem] = field(default_factory=list)
    urgent_small_basket: bool = False

@dataclass
class RoutingDecision:
    order_id: str
    eligible_for_autonomous: bool
    route_lane: str
    reasons: list[str]
    total_weight_kg: float
    total_volume_liters: float
    max_payload_kg: float
    max_volume_liters: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "order_id": self.order_id,
            "eligible_for_autonomous": self.eligible_for_autonomous,
            "route_lane": self.route_lane,
            "reasons": self.reasons,
            "total_weight_kg": self.total_weight_kg,
            "total_volume_liters": self.total_volume_liters,
            "max_payload_kg": self.max_payload_kg,
            "max_volume_liters": self.max_volume_liters,
        }

def evaluate_order(order: Order, max_payload_kg: float = 5.0, max_volume_liters: float = 18.0) -> RoutingDecision:
    total_w = round(sum(max(0.0, float(i.weight_kg)) for i in order.items), 3)
    total_v = round(sum(max(0.0, float(i.volume_liters)) for i in order.items), 3)
    reasons: list[str] = []
    hard_fallback = False
    needs_gate = False

    if total_w > max_payload_kg:
        hard_fallback = True
        reasons.append(f"exceeds_max_payload_{max_payload_kg}kg (payload over autonomous limit)")
    if total_v > max_volume_liters:
        hard_fallback = True
        reasons.append(f"exceeds_max_volume_{max_volume_liters}L (volume over autonomous limit)")

    for item in order.items:
        cat = (item.category or "ambient").strip().lower()
        if cat in HAZMAT_CATEGORIES and not item.hazmat_approved:
            hard_fallback = True
            reasons.append(f"hazmat_restricted:{item.sku} (hazmat item requires ground/manual dispatch)")
        elif cat in HAZMAT_CATEGORIES and item.hazmat_approved:
            needs_gate = True
            reasons.append(f"hazmat_verified_gate:{item.sku} (approved hazmat requires pre-flight/cell gate)")
        if cat in COLD_CHAIN_CATEGORIES and not item.temp_validated:
            needs_gate = True
            reasons.append(f"unvalidated_cold_chain:{item.sku} (cold-chain item missing temp validation)")

    if hard_fallback:
        return RoutingDecision(order.order_id, False, "ground_fallback", reasons, total_w, total_v, max_payload_kg, max_volume_liters)
    if needs_gate:
        return RoutingDecision(order.order_id, False, "gated_validation_required", reasons, total_w, total_v, max_payload_kg, max_volume_liters)

    reasons.append("within_payload_volume_and_handling_rules (all payload, temp, and hazmat checks passed)")
    if order.urgent_small_basket and total_w <= 3.0 and total_v <= 8.0:
        reasons.append("qualified_small_urgent_workflow (fast autonomous corridor fit)")
    return RoutingDecision(order.order_id, True, "autonomous_candidate", reasons, total_w, total_v, max_payload_kg, max_volume_liters)
