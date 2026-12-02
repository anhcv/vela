# Vela · Ads P3 — PAUSED campaign staged and verified

**02/12/2026 · production-only path approved by the owner**

P3 is complete. One campaign exists in `2600015713`: `VL-J4Y-US-SRCH-PROD-V01`,
**PAUSED**, campaign id **24579313626**, bound to `offer-10553191`'s current term version.
No spend is possible while it is paused.

## Owner decision

The plan's "test account first" step conflicts with the fixed facts (only `2600015713`, no second
client account). The owner chose **production only**: validate-only against production, then stage
PAUSED there. The test-account step is explicitly waived, not silently skipped.

## Live evidence

| Step | Result |
|---|---|
| `ads_deploy validate --blueprint bp-offer-10553191-v01` | **75 operations accepted**, request id `vcCBLInvCZYJm9u4LZZ1lw`, exit 0 |
| `ads_deploy stage --commit` | campaign **24579313626** created **PAUSED**, request id `c_YCSmWTmNKXl2XfILEO4w`, read-back **matches**, binding **1**, exit 0 |
| independent `ads_deploy readback` | `matches: true`, **0 differences** |
| rerun `stage --commit` | `skipped: already_bound`, no second campaign |

Read-back contents:

- status **PAUSED**, budget **450,000,000,000 micros** (450,000 VND), start
  `2026-12-03 00:00:00`, end `2026-12-09 23:59:59` (account timezone);
- geo `geoTargetConstants/2840` (US), language `languageConstants/1000` (English);
- 3 ad groups (`Product`, `Category`, `Long Tail`), all ENABLED at 500,000,000 micros;
- **50** keywords, **12** negative keywords, **6** RSAs;
- campaign budget and bid are inside the pilot envelope; the campaign is PAUSED.

Database rows:

- `deployment_intents`: one row, state `committed`, request id recorded.
- `deployments`: one row, campaign 24579313626, state `staged`, 75 operations.
- `campaign_bindings`: one active row, offer version
  `offer-10553191-v493bb233ee32611a`, experiment `pilot`.
- `campaign_state`: PAUSED, budget 450,000,000,000 micros, bid 500,000,000 micros.

The first live validate-only attempt returned a sanitized 400. A local-only probe (never committed,
not printed to stdout) showed v26 rejects `startDate`/`endDate`; v26 uses
`startDateTime`/`endDateTime` in `yyyy-MM-dd HH:mm:ss` account-local form. The builder, read-back
query and fake fixtures were corrected and the 75-operation validate-only then passed. A timestamp
bug where `resolved_at` used the stage start clock was also fixed; the one existing row was
corrected to its deployment-insert time (`2026-12-02T01:34:31.057Z`).

## Gate status

| Gate item | Status |
|---|---|
| validate-only | **passed live** (75 operations) |
| deploy to a test account | **waived by owner**; production-only validate-only + PAUSED staging |
| intent persisted before mutate | code + offline test; live intent created before the send |
| one committed send, no retry | live one send; offline timeout tests |
| PAUSED read-back matching name, budget, dates, geo, language, network, keywords, negatives, RSA | **passed live, 0 differences** |
| rerun does not duplicate | **passed live** (`already_bound`) |
| one active campaign per offer_version | DB unique index + live binding 1 |
| timeout reconciled by read-back | offline test (not induced live) |
| crash leaves unresolved intent visible | ordering + offline test |

**P3 gate passed with the owner-approved test-account waiver.** P4 has not been started.

## Tests

`Ran 319 tests in 6.917s — OK` (305 after P2 + 14 P3). All five P3 drill tests remain offline.

## Next — P4

`ads_metrics`, `ads_reconcile`, `vela_pnl`, dashboard. The campaign is PAUSED, so cost is zero
until P5; P4 must still prove coverage semantics, the seven-day account-timezone window, traffic
scope and the four P&L columns before any spend.
