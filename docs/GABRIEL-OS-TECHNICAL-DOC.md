# G.A.B.R.I.E.L. OS Technical Documentation

## 1. Architecture & Services

G.A.B.R.I.E.L. OS is HUBVERY's corridor readiness, order lane eligibility, and handoff telemetry backbone on `HUBVERY-platform/gabriel-os-apps`:

- **Signup & Corridor Readiness (`8001`, Python `ThreadingHTTPServer`):** Computes annual exception leakage, readiness score (`0–100`), readiness tier (`ready_now`, `gated_prep`, `baseline_only`), incentive matching, funnel stage tracking, and CSV export (`signups.json`).
- **Eligibility Screener (`8002`, Python `ThreadingHTTPServer`):** Evaluates single orders, JSON batches, and CSV batches against corridor payload (`kg`), volume (`L`), cold-chain temperature validation, and hazmat rules, with per-corridor profiles (`corridor-jax-1`, `corridor-jax-2`, `corridor-sav-1`, `default-corridor`) and per-request overrides.
- **Handoff Control Tower (`8080`, Node.js `http.createServer`):** Ingests manual events and HMAC-SHA256 signed webhooks (`POST /api/webhooks/handoff`), enforces replay skew windows (`WEBHOOK_MAX_SKEW_SEC`) and idempotency keys, computes SLA/latency metrics, and filters/exports events (`events.json`).

## 2. Canonical Schema & Routing Rules

- **Canonical Metadata:** `org_id`, `corridor_id`, `asset_class`, `rule_version`, `idempotency_key`.
- **Screener Route Lanes:**
  - `ground_fallback`: Payload or volume exceeds corridor/override limit, or unapproved hazmat item (`hazmat`, `dangerous_goods`, `flammable`, `lithium_battery`, `corrosive`).
  - `gated_validation_required`: Unvalidated cold-chain item (`refrigerated`, `cold_chain`, `frozen`, `chilled` with `temp_validated: false`) or approved hazmat requiring pre-flight/cell gating.
  - `autonomous_candidate`: Within payload/volume limits with valid cold-chain and hazmat posture.
- **Control Tower Stages:** `handoff_completed`, `exception`, `ground_fallback`.

## 3. Operations & Scripts

- `./scripts/seed-demo.sh`: Seed deterministic corridor signups and handoff events.
- `./scripts/status.sh`: Inspect `launchd` agents, service health, pipeline/telemetry counts, and log line counts.
- `./scripts/rotate-logs.sh`: Keep `logs/*.log` and `logs/*.err` rotated within size limits.
- Restart agents after code changes:
  ```zsh
  launchctl kickstart -k gui/$(id -u)/com.hubvery.gabriel.signup
  launchctl kickstart -k gui/$(id -u)/com.hubvery.gabriel.controltower
  launchctl kickstart -k gui/$(id -u)/com.hubvery.gabriel.screener
