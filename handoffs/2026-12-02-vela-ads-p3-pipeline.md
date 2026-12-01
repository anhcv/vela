# Vela · Ads P3 — deploy pipeline (offline complete, live gate pending)

**02/12/2026 · paused before the first live Google Ads mutation**

P3's code and offline tests are complete and committed. The live gate has **not** run: no
validate-only request, no campaign, no intent row and no binding exists on `2600015713` yet. This
is the clean resume point.

## Owner decision for P3

The plan's "test account first" step conflicts with the fixed facts (only `2600015713`, no second
client account). The owner chose **production only**: validate-only against the production client,
then stage the campaign PAUSED there. No test account will be touched.

## What was built

| Layer | Files |
|---|---|
| Library | `src/vela/ads/deploy.py` — operations builder, intent key, validate-only, one-send stage, name-based reconciliation, read-back and comparison, binding and campaign-state writes |
| CLI | `scripts/ads_deploy.py` — `validate`, `stage` (dry-run by default, `--commit` to write), `readback` |
| Tests | `tests/test_ads_p3_deploy.py` (14 tests), `tests/ads_p3_support.py` (fake Google Ads client and matching snapshot) |

Behaviour encoded:

- **Order:** load blueprint → reject an existing active binding/intent → validate-only → persist
  `deployment_intents` pending → one committed `googleAds:mutate` → parse
  `mutateOperationResponses` → read back by campaign ID → bind `campaign_bindings` → upsert
  `campaign_state`.
- **One send:** a transport timeout or an unreadable success is never retried. The campaign is
  looked up by its unique `VL-…` name; one match reconciles to committed, no match leaves the
  intent `unknown` and exits 2 visibly.
- **Crash safety:** the deployment row is written before the intent becomes committed, so a crash
  cannot leave a committed intent with no campaign record. A crash after the pending insert is
  reconciled by name on the next run instead of creating a duplicate.
- **Read-back gate:** the campaign must match name, PAUSED status, 450,000 VND budget, start/end,
  search-only network, US geo, English language, 3 ad groups, 50 keywords at 500 VND, 12
  negatives and all 6 RSAs. A mismatch marks the intent committed but creates **no binding**.
- **One active campaign per offer_version** is enforced by the pre-check and the DB unique index.
- **Bid invariants:** the operations builder uses 500 VND (500,000,000 micros) and refuses a
  blueprint that fails `blueprint.validate_payload`, including 501 and 1,000 VND.

The dry-run `stage` performs no writes; `--commit` is required for the mutate.

## Test evidence

```text
Ran 319 tests in 7.145s
OK
```

319 = 305 after P2 + 14 new P3 tests. The 14 cover: 75-operation shape and money, stable intent
key, campaign ID parsing, dry-run writes nothing, pending-before-mutate, validation failure sends
no commit, timeout reconciled by name, timeout without a campaign leaves `unknown`, rerun skips,
read-back mismatch stays unbound, existing binding wins, keyword diff, CLI validate, CLI
plan-then-commit.

## Live resume steps (not yet run)

Run from `D:\Mara\projects\vela` with `$env:PYTHONPATH='src'; $env:PYTHONUTF8='1'`.

1. **Validate-only** (no mutation; safe):
   ```powershell
   python scripts/ads_deploy.py validate --blueprint bp-offer-10553191-v01 --json
   ```
   This calls `googleAds:mutate` with `validateOnly=true` against `2600015713` through the MCC.
   Expected: 75 operations accepted. If it fails, read `.local/incidents/ads/`; likely causes are
   mutation access level, a v26 field (`manualCpc`, `containsEuPoliticalAdvertising`) or a
   temporary-resource-name shape. Fix the code, not the account.
2. **Stage PAUSED** (first real mutation; authorized):
   ```powershell
   python scripts/ads_deploy.py stage --blueprint bp-offer-10553191-v01 --commit --json
   ```
   Expected: campaign `VL-J4Y-US-SRCH-PROD-V01`, status PAUSED, bound to
   `offer-10553191`'s current version, intent committed, read-back matching.
3. **Read back independently:**
   ```powershell
   python scripts/ads_deploy.py readback --blueprint bp-offer-10553191-v01 --json
   ```
4. If `stage` returns exit 2 with `unknown_outcome`, **do not rerun the mutate**. Read back by
   name and inspect `deployment_intents`; the intent is visible and the campaign is PAUSED.

Blueprint dates are `2026-12-03` → `2026-12-09`. P5 must rebuild the blueprint with
`end_date = enable_date + 6` in `America/New_York` before enabling; the 7-day tranche rule is
already enforced.

## P3 gate status

| Gate item | Status |
|---|---|
| validate-only | **not run live** |
| intent persisted before mutate | offline test only |
| one committed send, no retry | offline test only |
| PAUSED read-back matching all fields | code + fake fixture; **not run live** |
| rerun does not duplicate | offline test only |
| one active campaign per offer_version | DB index + offline test |
| timeout reconciled by read-back | offline test only |
| crash leaves unresolved intent visible | ordering + offline test |

**P3 gate not passed.** P4–P6 have not been started.
