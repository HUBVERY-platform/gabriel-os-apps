from dataclasses import asdict, dataclass
from typing import List

VALID_CATEGORIES = {"ambient", "refrigerated", "bulk_heavy"}

@dataclass
class OrderItem:
    sku: str
    category: str
    weight_kg: float
    volume_liters: float
    temp_validated: bool = False
    def __post_init__(self):
        if not str(self.sku).strip():
            raise ValueError("sku is required")
        if self.category not in VALID_CATEGORIES:
            raise ValueError(f"invalid category: {self.category}")
        if self.weight_kg < 0 or self.volume_liters < 0:
            raise ValueError("negative weight or volume")

@dataclass
class Order:
    order_id: str
    items: List[OrderItem]
    urgent_small_basket: bool = False

@dataclass
class EligibilityDecision:
    order_id: str
    eligible_for_autonomous: bool
    route_lane: str
    reasons: List[str]
    total_weight_kg: float
    total_volume_liters: float
    max_payload_kg: float = 5.0
    max_volume_liters: float = 18.0
    def to_dict(self):
        return asdict(self)

def evaluate_order(order: Order, max_payload_kg: float = 5.0, max_volume_liters: float = 18.0) -> EligibilityDecision:
    tw = round(sum(i.weight_kg for i in order.items), 3)
    tv = round(sum(i.volume_liters for i in order.items), 3)
    reasons = []
    if not order.items:
        return EligibilityDecision(order.order_id, False, "ground_fallback", ["empty_order_items"], tw, tv, max_payload_kg, max_volume_liters)
    if any(i.category == "bulk_heavy" for i in order.items):
        reasons.append("contains_bulk_or_heavy_item")
    if tw > max_payload_kg:
        reasons.append(f"exceeds_max_payload_{max_payload_kg}kg")
    if tv > max_volume_liters:
        reasons.append(f"exceeds_max_volume_{max_volume_liters}L")
    unval = [i.sku for i in order.items if i.category == "refrigerated" and not i.temp_validated]
    if unval:
        reasons.append(f"unvalidated_temp_items:{','.join(unval)}")
    if reasons:
        lane = "gated_validation_required" if all(r.startswith("unvalidated_temp_items") for r in reasons) else "ground_fallback"
        return EligibilityDecision(order.order_id, False, lane, reasons, tw, tv, max_payload_kg, max_volume_liters)
    reasons.append("within_payload_volume_and_handling_rules")
    if order.urgent_small_basket:
        reasons.append("qualified_small_urgent_workflow")
    return EligibilityDecision(order.order_id, True, "autonomous_candidate", reasons, tw, tv, max_payload_kg, max_volume_liters)
