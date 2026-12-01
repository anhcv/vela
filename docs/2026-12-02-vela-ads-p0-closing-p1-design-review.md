# Vela Ads P0 closing review and P1 design review

2 December 2026. Reviewed the working tree at `609e3dc` against the [third P0 review](2026-12-02-vela-ads-p0-third-review.md) and the [implementation plan](../handoffs/2026-12-01-vela-ads-final-implementation-plan.md).

## P0 verdict

**Block P0 acceptance.** The client rejects Google’s documented success response for a committed mutation, and the credential writer relies on directory permissions that are too broad in this workspace.

The requested suite reported **225 tests, OK**. The review used mocked responses, temporary fixtures, and read-only workspace inspection.

## Part 1: Closing findings

1. **Pass, acceptable. Provider-controlled diagnostics.** I injected a synthetic secret into `error.message`, the `request-id` header, `errorCode`, and the returned customer ID. It reached neither the JSON envelope nor the incident payload in any of the four cases. The client uses fixed error messages and filters diagnostic IDs and codes. [api.py:242](../src/vela/ads/api.py#L242) · [redact.py:13](../src/vela/ads/redact.py#L13) · [ads_account.py:59](../scripts/ads_account.py#L59)
2. **Blocking here. Windows credential-file permissions.** Atomic replacement is a defensible choice when the credential directory itself has restrictive inherited permissions. The Vela directory grants inherited Modify access to `Authenticated Users`, and the writer creates its temporary credential file there. The caveat is in the code. I found it missing from the credentials guide. Keep atomic replacement and use a credential directory whose inherited ACL permits only the intended readers and writers. This check covered directory metadata only. [auth.py:174](../src/vela/ads/auth.py#L174) · [Credential guide:177](ads-credentials-setup.md#4-bí-mật)
3. **Blocking. Mutation acknowledgement uses the wrong field.** An empty object and a short acknowledgement each produced `unknown_outcome=true` after one send. A valid one-operation response also produced `unknown_outcome=true` because the code reads `results` while Google v26 returns `mutateOperationResponses`. The current success fixture uses the same wrong key. Change the key and test a valid Google-shaped response alongside empty and short responses. [api.py:343](../src/vela/ads/api.py#L343) · [test_ads_api.py:300](../tests/test_ads_api.py#L300) · [Google v26 REST example](https://developers.google.com/google-ads/api/docs/campaigns/search-campaigns/getting-started)
4. **Minor, acceptable for P0. Response typing is partly fixed.** `nextPageToken: false` and a malformed resource-list entry were rejected. Explicit `null` still ends pagination successfully, and a customer resource with a trailing newline or ten Unicode digits still passes. Reject present non-string tokens and use `fullmatch` with `[0-9]{10}` for customer IDs. Fix this before a reporting caller relies on the client to establish complete coverage. [api.py:277](../src/vela/ads/api.py#L277) · [api.py:318](../src/vela/ads/api.py#L318) · [redact.py:15](../src/vela/ads/redact.py#L15)
5. **Pass, acceptable. Run logging.** A temporary fixture confirmed that `status` creates no database and returns `run: null`. The database path is repository-anchored, and a simulated recording failure still produced one JSON object with `run: null`. [ads_auth.py:139](../scripts/ads_auth.py#L139) · [store.py:20](../src/vela/ads/store.py#L20) · [ads_account.py:144](../scripts/ads_account.py#L144)

## Part 2: P1 design risks

1. **A partial or wrongly scoped read can publish a false commission delta.** The existing partnership paginator exits successfully when `hasNextPage` is true but the cursor is missing. Reuse the session transport, and give analytics its own strict pagination and completeness checks. Record the account, scope, currency, metric definition, and collection window. Keep partial rows for diagnosis and advance the complete watermark only after a verified terminal page. Prove this with one replayable report before scaling collection. [ap/api.py:363](../scripts/ap/api.py#L363) · [Collabs API inventory:56](collabs-api.md) · [Plan:128](../handoffs/2026-12-01-vela-ads-final-implementation-plan.md#42-affiliate-input-aff_)
2. **Catalog history can falsely confirm a link or hide a partnership.** Drive export from `partnerships` and join applications and brands for context so a missing application does not erase an offer. The upsert retains the old link while advancing `synced_at`. Only a fresh observation that actually contains the link should confirm it. Keep freshness in observations, separate from immutable terms. The checksum index also needs an explicit rule for a link changing from A to B and back to A, so the effective history survives. [applystore.py:505](../src/vela/applystore.py#L505) · [store.py:37](../src/vela/ads/store.py#L37)
3. **A retry can count a second deliberate tracking visit.** Reserve the daily attempt durably before sending the GET. Count a timeout as an attempted visit because the request may have reached the tracker. Keep passive checks free of tracking HTTP requests, and avoid automatically following a redirect back through the tracking URL. [Plan:123](../handoffs/2026-12-01-vela-ads-final-implementation-plan.md#42-affiliate-input-aff_)

## Part 3: A, B, and C

- **A. Use the original capture timestamp in UTC, with a stable capture ID.** When the source supplies no cutoff, label the timestamp as client-observed and persist it with the captured response. Replays reuse the original ID and timestamp. A fresh read gets a new capture even if the totals are identical. A UTC date is useful for aggregation, but using it as the observation key hides intraday changes. Preserve the collection start and end for paginated reads.
- **B. Keep cash at account level.** Leave payout out of `offer_periods`. Record account, currency, payout ID, status, and paid date separately. Offer-level cash stays unknown until a reliable partnership breakdown exists.
- **C. A partial page accepted as complete is worse.** It can manufacture a gain, a reversal, or a zero and then contaminate the next baseline. Reject an ambiguous capture for reconciliation, preserve the last complete watermark, and retry within a bound. The guard can use the resulting unknown state to withhold spend increases.

## P1 acceptance test

**One account, one partnership, four same-day captures.** At 09:00, a complete read shows 100 commission minor units. At noon, page one shows 900, claims another page, and has no cursor. A complete retry shows 120. At 17:00, another complete read shows 110. Replay the exact 120 capture twice.

Assert that the noon partial is retained for diagnosis and never advances the watermark. The complete series must be `100 → 120 → 110`, with exactly one stored copy of the replayed capture and deltas of `+20` and `−10`. The proposed daily key cannot preserve that series, and the existing paginator would accept the broken noon page.

## Next step

One **focused P0 recheck** is worth doing after the acknowledgement fixture and credential-directory ACL are corrected. A broad fourth pass adds little. **Start P1’s fixture and reconciliation work now** using the acceptance test above.
