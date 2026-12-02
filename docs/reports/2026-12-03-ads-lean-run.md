# Vela · Ads lean run — implementation and live report

**03/12/2026 · blueprint schema 2 · 446 tests · 3 offers with a link · 0 tier deployable**

This report records what was built from the
[lean plan](../2026-12-02-vela-ads-lean-plan.md), what happened when the engine ran
on the real offers, and why no campaign was created. The short version: the engine
now refuses an unaffordable campaign before it spends anything, and on today's
offers every tier is unaffordable at the approved 500 VND bid.

---

## 1. What was built

| Module | Responsibility | I/O | Tests |
|---|---|---|---|
| `pagefacts.py` | Read a landing page into product facts | link → facts dict | 10 |
| `copyai.py` | Ask the model, cache the answer | facts → payload or `None` | 10 |
| `creative.py` | Assemble one ad from keywords, model, pool | inputs → 15/4/6/4 | 15 |
| `keywordplan.py` | Keyword Planner → tiered CSV | seeds → CSV rows | 17 |
| `keywords.py` | Keyword set contract with measured CPC | CSV → stored set | 9 |
| `econ.py` | Commission, break-even, tier ceiling | offer + AOV → economics | 8 |
| `blueprint.py` | Immutable schema v2 campaign | parts → validated payload | 17 |
| `deploy.py` | PAUSED staging, read-back, assets | payload → campaign | 14 |

Every module is pure or single-purpose: `creative` never touches the network, `copyai`
never decides policy, `blueprint` never calls Google. The CLI only orders them.

The old `ads_creative.py` is deleted; its draft step is `ads_blueprint draft`.
`ads_keywords.py` gains `research`, which writes the CSV that `import` reads back.

```powershell
python scripts/ads_keywords.py research --offer offer-10553191 --seeds "jeans4you,jeans for women" --out .local/ads-keywords/x.csv
python scripts/ads_keywords.py import  --offer offer-10553191 --file .local/ads-keywords/x.csv --source keyword_planner --metric-type search_volume
python scripts/ads_blueprint.py draft   --offer offer-10553191     # copy preview, no store
python scripts/ads_blueprint.py build   --offer offer-10553191 --aov-vnd 1785000
python scripts/ads_deploy.py    stage   --blueprint bp-offer-10553191-v02
```

---

## 2. Why the system had only one offer with a link

Answering the question directly: the Collabs orders were there, the **sync was
stale and the ads database was staler**.

1. `ap_sync` runs per identity and stores a partnership's `affiliateLink` only by
   reading that partnership's profile. Identity 15's last sync was 30/11, so the
   Art-O-Rama approval (email 02/12 22:23) did not exist in the catalog.
2. `aff_offers export` had last run when the catalog held 275 partnerships. The
   catalog now holds 476; the ads database was still showing 275 offers with one
   link.
3. A link exists only when the merchant issues it. Zero Waste MVMT, Cross & Crown
   and arrlea are `JOINED` but Collabs returns no `affiliateLink` for them yet.

After `ap_sync --all` and a fresh export: **476 offers, 6 open, 3 with a link**.

| Offer | Brand | Link | Commission |
|---|---|---|---|
| `offer-10552801` | Art-O-Rama Shop | `artoramashop.com?dt_id=3808987` | rule is `value 0`, unpriceable |
| `offer-10553084` | Taylor Mafia Surf Store | `taylormafiasurfstore.com/BADGER31281616` | 15% |
| `offer-10553191` | Jeans4you.shop | `jeans4you.shop/VATHUD6740` | 10% |

---

## 3. The run, tier by tier

### Jeans4you (`bp-offer-10553191-v02`, 15 keywords)

| Tier | Keywords | Monthly volume | Top-of-page CPC | Bid | Verdict |
|---|---:|---:|---:|---:|---|
| Core Brand | 3 | **20** | — | — | `volume_too_low` |
| Product Terms | 6 | 1,225,500 | **69,471 VND** | 500 | `cpc_above_cap` |
| Long Tail | 6 | 562,500 | **97,442 VND** | 500 | `cpc_above_cap` |

Commission is 178,500 VND/order, so the economics ceiling is **1,428 VND** per
click. The cheapest tier needs 69,471 VND — 49× the ceiling and 139× the approved
bid.

### Taylor Mafia Surf Store (`bp-offer-10553084-v03`, 12 keywords)

| Tier | Keywords | Monthly volume | Top-of-page CPC | Bid | Verdict |
|---|---:|---:|---:|---:|---|
| Core Brand | 0 | 0 | — | — | `too_few_keywords` |
| Product Terms | 6 | 411,000 | **92,921 VND** | 500 | `cpc_above_cap` |
| Long Tail | 6 | 665,500 | **89,309 VND** | 500 | `cpc_above_cap` |

Commission 375,000 VND/order, ceiling **3,000 VND**. The tiers need 89,000–93,000.

### Art-O-Rama Shop

Commission rule arrives as `{"type":"PERCENTAGE","value":0,"segmentValue":15}`, so
the terms cannot be priced and `build` refuses. Copy still runs:
`ads_blueprint draft --offer offer-10552801` produced 15 headlines, 4 descriptions,
6 sitelinks and 4 callouts written for art, from the keyword set and the page.

---

## 4. What this proves about the pilot

The campaign that ran 1–7 December at 500 VND was **139× below the cheapest
measured top-of-page bid** for its own keywords. Zero impressions was arithmetic,
not bad luck.

Raising the cap does not rescue it. At the measured 69,471 VND click and a 1%
conversion rate, break-even needs **6,947,100 VND of commission per order**
(~273 USD). The offer pays 178,500 VND. US Search on a 10–15% affiliate commission
cannot be made profitable by bid selection; only a cheap query can — which means
brand terms, and this brand is searched 20 times a month.

The engine now says this before a campaign exists, with the number that decided it.

---

## 5. Defects found on live data and fixed

| # | Symptom | Cause | Fix |
|---|---|---|---|
| 1 | Fixture keyword set shadowed the new one | `load_set` ordered by id text | order by insertion (`rowid`) |
| 2 | Every "surf" query became a brand query | brand match on any brand word | one-word brand = that word; multi-word brand needs two |
| 3 | Art-O-Rama's product type was "Wave" | "art" was filtered as a brand word | brand words may be the product type |
| 4 | Art-O-Rama could not be planned at all | `load_offer` always priced commission | `require_commission`; copy and research do not price |
| 5 | A verified pause left `campaign_state` ENABLED | pause never wrote state | write PAUSED after a verified pause |
| 6 | `research` crashed on a missing folder | `write_csv` did not create it | create the parent directory |
| 7 | A 1-keyword tier broke the import | set contract rejects <3 per tier | drop thin tiers during selection |

Note: Shopify's `/products.json` answered **429/403** for all three stores, so the
facts layer falls back to headings and then keywords. That is the designed
degradation, not a failure, but it means copy quality leans on the model.

---

## 6. State left behind

| Thing | State |
|---|---|
| Campaign `24579313626` | **PAUSED**, verified by read-back at 18:23Z and re-confirmed 18:28Z |
| `campaign_state` | PAUSED (after defect 5 was fixed) |
| Spend | **0 VND** for the whole campaign |
| Blueprints | `jeans4you v02`, `taylor mafia v03`, all tiers withheld with a reason |
| Copy cache | 3 brands; replays cost no model call |
| Tests | 446 green |

Known constraint: `stage` binds one campaign per `offer_version_id`. A new blueprint
for an already-bound offer version returns `already_bound` — replacing a live
campaign needs a binding retire step, which does not exist yet.

---

## 7. Decision needed

| Option | Meaning | What it costs |
|---|---|---|
| **A. Brand-only** | Run only brand terms where the CPC is a few hundred VND | Jeans4you has 20 searches/month; Taylor Mafia 0. Nothing to buy |
| **B. Loss-leader** | Raise the bid cap to the measured CPC and accept ~0.1 ROAS for data | 20,000,000 VND buys ~290 clicks at 69,471 VND; ~3 orders |
| **C. Different offer or market** | Wait for an offer whose commission per order clears the market CPC | The engine is ready; only the offer is missing |

The engine supports all three without a code change. Option B needs one new
`ads_launch prepare --bid-cap` value and a fresh approval; option A needs a brand
with search volume; option C needs nothing.

Recommendation: **C**, with the engine kept warm on brand terms for any offer whose
brand is actually searched. Spending on B buys 3 orders for 20 million VND.
