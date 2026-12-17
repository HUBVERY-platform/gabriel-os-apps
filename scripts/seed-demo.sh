#!/usr/bin/env zsh
set -euo pipefail

ROOT_DIR="${1:-$HOME/gabriel-os-apps}"
SIGNUP_FILE="$ROOT_DIR/signup-incentive-app/signups.json"
EVENTS_FILE="$ROOT_DIR/handoff-control-tower/events.json"

mkdir -p "$(dirname "$SIGNUP_FILE")" "$(dirname "$EVENTS_FILE")"

cat <<'JSON' > "$SIGNUP_FILE"
[
  {
    "id": "SGN-3",
    "company": "Southeast Cold & Parcel Hub",
    "corridor_id": "corridor-jax-1",
    "workflow_type": "small_urgent_parcel_handoff",
    "weekly_workflows": 4200,
    "exception_rate_pct": 8.5,
    "cost_per_issue_usd": 7.0,
    "weekly_issues_est": 357.0,
    "annual_leak_usd": 129948.0,
    "readiness_score": 100,
    "readiness_tier": "ready_now",
    "incentive_id": "rate-lock",
    "incentive": {
      "id": "rate-lock",
      "name": "Design-Partner / Early-Adopter Rate Lock",
      "hook": "Preferred base/usage terms or priority onboarding for early milestone commitments.",
      "gate": "Tied to committed workflow volume milestones and mutual readiness checkpoints."
    },
    "funnel_stage": "active_pilot",
    "created_at": "2026-12-16T22:00:00+00:00"
  },
  {
    "id": "SGN-2",
    "company": "First Coast Micro-Fulfillment",
    "corridor_id": "corridor-jax-2",
    "workflow_type": "bounded_handoff",
    "weekly_workflows": 2600,
    "exception_rate_pct": 11.5,
    "cost_per_issue_usd": 6.0,
    "weekly_issues_est": 299.0,
    "annual_leak_usd": 93288.0,
    "readiness_score": 85,
    "readiness_tier": "ready_now",
    "incentive_id": "partner-launch-kit",
    "incentive": {
      "id": "partner-launch-kit",
      "name": "Partner-Backed \"First-Site / First-Corridor\" Kit",
      "hook": "Pre-built connector templates and readiness checklists for supported OEM/fleet/site stacks.",
      "gate": "Supported partner stack + defined first site/corridor boundary."
    },
    "funnel_stage": "qualified_fit",
    "created_at": "2026-12-16T21:30:00+00:00"
  },
  {
    "id": "SGN-1",
    "company": "Atlantic Regional Carrier",
    "corridor_id": "corridor-sav-1",
    "workflow_type": "gated_cold_chain_handoff",
    "weekly_workflows": 1400,
    "exception_rate_pct": 21.0,
    "cost_per_issue_usd": 8.0,
    "weekly_issues_est": 294.0,
    "annual_leak_usd": 122304.0,
    "readiness_score": 40,
    "readiness_tier": "baseline_only",
    "incentive_id": "baseline-scorecard",
    "incentive": {
      "id": "baseline-scorecard",
      "name": "Free \"Workflow & Cost Baseline\" Scorecard",
      "hook": "Instant diagnostic benchmark on time, exception, and delivery cost leakage.",
      "gate": "Bounded workflow baseline data captured; no CapEx or consulting commitment."
    },
    "funnel_stage": "signup_baseline_requested",
    "created_at": "2026-12-16T21:00:00+00:00"
  }
]
JSON

cat <<'JSON' > "$EVENTS_FILE"
[
  {
    "id": "EVT-4",
    "workflowId": "WF-JAX-104",
    "orderId": "ORD-JAX-104",
    "orgId": "hubvery",
    "corridorId": "corridor-jax-1",
    "assetClass": "autonomous_drone",
    "ruleVersion": "rules-v1.0.0",
    "idempotencyKey": "IDEM-WF-JAX-104",
    "stage": "handoff_completed",
    "exceptionType": null,
    "latencySec": 94,
    "source": "jax-hub-east",
    "ts": "2026-12-16T23:40:00.000Z"
  },
  {
    "id": "EVT-3",
    "workflowId": "WF-JAX-103",
    "orderId": "ORD-JAX-103",
    "orgId": "hubvery",
    "corridorId": "corridor-jax-1",
    "assetClass": "ground_robot",
    "ruleVersion": "rules-v1.0.0",
    "idempotencyKey": "IDEM-WF-JAX-103",
    "stage": "ground_fallback",
    "exceptionType": "hazmat_restricted",
    "latencySec": 192,
    "source": "jax-hub-east",
    "ts": "2026-12-16T23:25:00.000Z"
  },
  {
    "id": "EVT-2",
    "workflowId": "WF-JAX-102",
    "orderId": "ORD-JAX-102",
    "orgId": "hubvery",
    "corridorId": "corridor-jax-2",
    "assetClass": "hybrid_cell",
    "ruleVersion": "rules-v1.0.0",
    "idempotencyKey": "IDEM-WF-JAX-102",
    "stage": "handoff_completed",
    "exceptionType": null,
    "latencySec": 118,
    "source": "jax-north-cell",
    "ts": "2026-12-16T23:10:00.000Z"
  },
  {
    "id": "EVT-1",
    "workflowId": "WF-JAX-101",
    "orderId": "ORD-JAX-101",
    "orgId": "hubvery",
    "corridor_id": "corridor-sav-1",
    "corridorId": "corridor-sav-1",
    "assetClass": "ground_courier",
    "ruleVersion": "rules-v1.0.0",
    "idempotencyKey": "IDEM-WF-JAX-101",
    "stage": "exception",
    "exceptionType": "unvalidated_cold_chain",
    "latencySec": 165,
    "source": "sav-relay",
    "ts": "2026-12-16T23:00:00.000Z"
  }
]
JSON

echo "Seeded demo datasets:"
echo "  - $SIGNUP_FILE (3 corridors: ready_now + baseline_only)"
echo "  - $EVENTS_FILE (4 events across corridor-jax-1, corridor-jax-2, corridor-sav-1)"
