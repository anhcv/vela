# Vela · Brand ads run — two campaigns live

**03/12/2026 02:35 (+07) · blueprint schema 3 · 467 tests · 2 campaigns ENABLED**

Brand-only is live on the two offers whose brand is searched. This report records
the shape that shipped, the numbers behind each decision, the seven defects the
live account exposed, and the three offers that are still waiting for a link.

---

## 1. What is running

| Offer | Campaign | Bid | Volume/mo | Blueprint |
|---|---|---|---:|---|
| Art-O-Rama Shop | `24594220042` `VL-AOR-US-SRCH-BRAND-V04` | 3,000 VND | 370 | `bp-offer-10552801-v03` |
| Jeans4you.shop | `24583108551` `VL-J4Y-US-SRCH-BRAND-V04` | 300 VND (floor) | 30 | `bp-offer-10553191-v04` |
| Taylor Mafia Surf Store | — | — | 0 | `bp-offer-10553084-v04`, withheld `volume_too_low` |

- Budget **50,000 VND/day** each, 7-day tranche to **2026-12-08 23:59:59**
  (America/New_York), Manual CPC, Search only, US/en.
- Approvals: `appr-offer-10552801-…-2026-12-02` and `appr-offer-10553191-…-2026-12-02`,
  each `daily_cap_native=50,000`, `bid_cap_brand=3,000`, total cap 20,000,000 VND.
- Worst case for the tranche: 2 × 50,000 × 7 = **700,000 VND**, inside the envelope.
- Prior generations (V03, and the December generic pilot `24579313626`) are PAUSED
  and their bindings retired.

## 2. The keyword set is built from the link, not the planner

The first three keywords always exist, in this order, whether or not the planner
has data for them:

```
artoramashop.com     (the final URL's host)
artoramashop         (the host without its suffix)
art o rama           (the brand, as a person types it)
art o rama shop      + brand ideas from Keyword Planner, by volume
art o rama t shirts
```

Art-O-Rama: 5 keywords, 370 searches/month, reference price 3,006 VND (the *low*
end of the top-of-page range; the high end, 93,564 VND, is what Jerry's Artarama
pays for the same string). Jeans4you: 5 keywords, 30/month, no planner price, so
the bid is the 300 VND floor and `cpc_source=assumed_floor`.

Commission: Art-O-Rama 15% supplied by the owner (`commission_source=operator`,
AOV 1,000,000 VND assumed); Jeans4you 10% from the catalog. Ceilings: 3,600 and
2,400 VND per click.

## 3. Copy and Ad Strength

Every ad has **15 headlines and 4 descriptions**. The keywords lead:

```
art o rama / art o rama shop / art o rama t shirts / artoramashop / artoramashop.com
Shop Shirts at Art-O-Rama / Find Your Next Shirt / Browse Shirts Today …
```

Then 6 sitelinks and 4 callouts. Structured snippets were skipped on both: fewer
than three grounded values survived the filter (the Art-O-Rama page answers 403,
so the only product signal is the keyword set itself). Images are fetched and
stored but **cannot be linked**: v26 refuses `AD_IMAGE`, `IMAGE` and
`MARKETING_IMAGE` for a SEARCH campaign at validate time.

Ad Strength reads **PENDING** on both new ads — Google computes it after review,
which the old campaign shows takes minutes to hours. The old generic ad, for
comparison, reads **5 POOR + 1 AVERAGE at 8 headlines**. The measurement loop is
in place; the value is not in yet.

## 4. Seven defects only the live account could show

| # | Symptom | Cause | Fix |
|---|---|---|---|
| 1 | Validate rejected with `UNRECOGNIZED_FIELD` | `path1/path2` sit on `responsiveSearchAd`, not on `Ad` | moved back; read-back reads them from the RSA |
| 2 | Read-back lost every campaign asset | `campaign_asset` rows nest `fieldType` under `campaignAsset` and the asset under `asset`; the query also did not select `campaign.id` | read the nested shape, select the id |
| 3 | Keyword bids read back null | a keyword without its own bid inherits the ad group's | inherit in the read-back |
| 4 | Read-back failed on the start date | Google rounds a start already in the past to the creation moment | compare the date; enable leaves a started window alone (the API refuses `CANNOT_MODIFY_START_DATE_IF_ALREADY_STARTED`) |
| 5 | Images refused | image extensions are not linkable to SEARCH in v26 | image stays evidence, campaign ships without it |
| 6 | A committed campaign with no binding | the read-back raised after the mutate | `ads_deploy adopt` binds after a clean read-back; `ads_deploy release` retires a binding only when the live campaign is verified stopped |
| 7 | Brand ads shipped without their keywords | `assemble_brand` read `item["text"]`, keyword sets store `item["keyword"]`; the brand short form also produced "Shop Art-O-Rama Shop" and "Rama" as a product type | fixed, both campaigns rebuilt and redeployed as V04 |

## 5. Still waiting on links

The catalog holds **515 offers, 6 open, 3 with a link**. A fresh per-identity sync
of the three approved accounts still returns no `affiliateLink` from Collabs:

| Brand | Identity | State |
|---|---|---|
| Zero Waste MVMT | 0001 | JOINED, no link issued by the merchant |
| Cross & Crown | 0023 | JOINED, no link issued by the merchant |
| arrlea | 0037 | JOINED, no link issued by the merchant |

Two full `ap_sync --all` runs (02:20 and 02:30) captured identities up to 15 and
then stalled on a session that needs a browser login; a targeted run of 16–25
stalled the same way. The catalog is therefore complete for 0001–0015 — which is
where all three links live (Taylor Mafia belongs to 0012, not 0015) — and stale
for the rest. Resuming is one command per chunk once the sessions are refreshed:

```powershell
python scripts/ap_keepalive.py --due
python scripts/ap_sync.py --identities 16-50
python scripts/aff_offers.py export
```

The engine needs only a link to take a new offer through
`research → import → build → stage → enable`.

## 5b. Follow-up the next morning (03/12 10:30)

- **Ad Strength arrived: EXCELLENT on both live campaigns.** The V03 generation
  (keywords missing from headlines) reads POOR and GOOD; the old generic read
  POOR/AVERAGE. The copy shape is what moved the score.
- Both ads are **APPROVED**, both campaigns **SERVING**, and every keyword is
  **ELIGIBLE** except two that Google marks "rarely served" (`jeans4you lt`,
  `jeans4you reviews`).
- **Impressions are still 0** after roughly eight hours. Brand volume is 370 and
  30 searches a month, and report rows lag, so this is not yet evidence — but it
  is the first number that matters and it must be read again after 24 hours.
- A fourth offer arrived: **ECO FACE PLATINUM** (identity 0084, 10%). It built
  and was **withheld at `cpc_above_cap`**: the measured low top-of-page bid is
  14,396 VND against a 3,000 VND brand cap and a 2,400 VND economics ceiling, on
  30 searches a month. Paying that would need a 14% conversion rate.

## 5c. Four more offers, and why none of them starts (03/12 11:00)

Mail is now the trigger: `collab_mail.py` reads "New collab" messages, maps the
recipient to an identity and syncs only that account. Seven messages resolved to
six identities in about two minutes, and the catalog went from 4 to **8 linked
offers**. Each new offer was researched, imported and built:

| Offer | Commission | Volume/mo | Low top-of-page CPC | Verdict |
|---|---:|---:|---:|---|
| LaceMade | 10% | 42,750 | 52,507 VND | `cpc_above_cap` |
| Phone Loops | 15% | 2,020 | 9,327 VND | `cpc_above_cap` |
| LA CHAISE | 10% | 1,320 | 51,100 VND | `cpc_above_cap` |
| ArtZMiami | 20% | 490 | 121,188 VND | `cpc_above_cap` |

The brand bid cap is 3,000 VND and the gate refuses a reference more than twice
that. Every one of these brands is contested at 9k–121k. The economics ceiling
makes it worse: at a 1,000,000 VND order, 10–20% commission pays 100,000–200,000
VND, so a 3% conversion rate supports **2,400–4,800 VND** per click. Even a
perfectly won auction at 52,507 VND would need a 15% conversion rate on LaceMade.

That is the finding, not a bug: affiliate brand ads only clear their own cost
where the brand has almost no paid competition. Art-O-Rama (3,006 VND) and
Jeans4you (no measured price) are that case; the four new brands are not.

## 6. What to watch

1. `ad_group_ad.ad_strength` on both new ads — expected to settle within hours.
2. `ads_metrics.py collect` tomorrow: impressions must be **> 0**. A brand term at
   3,000 VND should serve; if it does not, the bid is still under the floor.
3. Clicks → `ads_reconcile.py run` → commission. At 15% of a 1,000,000 VND order,
   break-even CVR at 3,000 VND is **2%**; at 300 VND it is **0.2%**.
