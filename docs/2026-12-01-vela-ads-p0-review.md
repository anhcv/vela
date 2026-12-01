# Vela Ads P0 implementation review

1 December 2026. Reviewed the uncommitted P0 implementation at `67cd2a2` against the approved v2 plan.

**Verdict: Block P0 acceptance.** Google v26 Search rejects the request both child-account commands send, and a simulated OAuth failure put credential values in CLI output and the incident payload. All five runs of the 185-test suite passed. The Windows Task Scheduler refresh and live child-account verification remain pending while credentials are placeholders. [Approved P0 acceptance criteria](../handoffs/2026-12-01-vela-ads-final-implementation-plan.md)

## Findings

1. **Blocker. OAuth errors can expose secrets.** A synthetic refresh exception containing a client secret and refresh token reached both `ads_auth check --json` and the payload destined for its incident file. The REST client copies upstream messages too, and the login handler copies raw OAuth exceptions. The installed `requests-oauthlib` also logs token-exchange request bodies, response bodies and tokens at DEBUG. Use fixed messages keyed by allowlisted reasons and retain the request ID for diagnosis. Suppress token-exchange debug records and omit secrets from the settings object's representation. No real credential exposure was observed during the review. [api.py:134](../src/vela/ads/api.py#L134) · [api.py:235](../src/vela/ads/api.py#L235) · [ads_auth.py:56](../scripts/ads_auth.py#L56) · [config.py:33](../src/vela/ads/config.py#L33)
2. **Blocker. Every v26 Search request sends a rejected field.** The client always includes `pageSize`, which Google v26 rejects with `PAGE_SIZE_NOT_SUPPORTED`. Both `ads_account inspect` and `capability` call this path. Remove the field and the public page-size argument. Send `query` on the first request and add `pageToken` on subsequent requests. The mock test accepts the invalid request shape. [api.py:192](../src/vela/ads/api.py#L192) · [test_ads_api.py:124](../tests/test_ads_api.py#L124) · [Google v26 Search reference](https://developers.google.com/google-ads/api/reference/rpc/v26/GoogleAdsService/Search?transport=rest)
3. **Major. Incomplete reads can look complete.** When the page cap is reached and a next token remains, Search returns the accumulated rows as a successful list. A malformed HTTP 200 becomes an empty list. Both occurred in mock probes. A later metrics caller could mark coverage complete and turn missing campaign dates into zero spend. Require a valid response and the final page before returning a complete result. Surface a typed failure or explicit partial result when the cap is reached. For a committed mutation, a malformed 200 also leaves the outcome unknown. [api.py:71](../src/vela/ads/api.py#L71) · [api.py:165](../src/vela/ads/api.py#L165) · [api.py:198](../src/vela/ads/api.py#L198)
4. **Major. Transport failures and a late 401 escape the retry contract.** A mutation timeout made one request and raised raw `requests.Timeout` with no `unknown_outcome`. The same failure in `ads_account inspect --json` produced zero stdout bytes. In a separate probe, `429 → 503 → 401` refreshed once, skipped the post-refresh request, and reported `transient`. Catch transport failures at the client boundary, keep read retries bounded, mark an ambiguous committed mutation for read-back after one send, and reserve one post-refresh retry independently of the backoff budget. Keep the HTTP 5xx behavior that already marks committed mutations as unknown after one send. A `validateOnly` call cannot commit and should carry that distinction. [api.py:151](../src/vela/ads/api.py#L151) · [api.py:212](../src/vela/ads/api.py#L212) · [ads_account.py:111](../scripts/ads_account.py#L111)
5. **Major. Login breaks the one-object stdout contract and can overwrite unrelated configuration changes.** The manual OAuth helper emits two stdout lines before prompting. The local OAuth library also prints the supplied prompt, and the existing prompt omits the URL promised by `--no-browser`. The writer rewrites the entire file in place. It appends a second assignment when an existing key uses `export` or spaces around `=`, both accepted by the reader. Route prompts and URLs to stderr under `--json`, give local consent a finite timeout, and replace the file atomically under a lock using the reader's assignment syntax. Preserve unrelated lines, line endings and file access controls. [ads_auth.py:45](../scripts/ads_auth.py#L45) · [ads_auth.py:88](../scripts/ads_auth.py#L88) · [auth.py:44](../src/vela/ads/auth.py#L44) · [auth.py:59](../src/vela/ads/auth.py#L59) · [auth.py:86](../src/vela/ads/auth.py#L86)
6. **Major. Account inspection can imply readiness for the wrong target.** The ID cleaner silently converts letters plus digits into a usable ID. `inspect` accepts a manager response and labels any test account `test_only`, although a project with production access can also query test accounts. Separately, status detects placeholders from the file while the runtime can take different values from the process environment. Validate the documented ten-digit ID formats and use one effective configuration for status and runtime, including rejecting required placeholders before network calls. Check the returned ID and whether it is a child. Report account type and proven production-read access as separate facts, with the exact project tier sourced from Cloud Console if needed. Pin `v26` or require an explicit, tested version upgrade. [config.py:73](../src/vela/ads/config.py#L73) · [config.py:83](../src/vela/ads/config.py#L83) · [ads_auth.py:21](../scripts/ads_auth.py#L21) · [ads_account.py:58](../scripts/ads_account.py#L58) · [Google Ads account hierarchy](https://developers.google.com/google-ads/api/docs/account-management/get-account-hierarchy) · [Google Ads project access levels](https://developers.google.com/google-ads/api/docs/api-policy/access-levels)
7. **Major for P1. An omitted observation state becomes complete.** A synthetic snapshot inserted without `observation_state` was stored as `complete`. Require the importer to supply an explicit state and enforce the allowed states at storage. The snapshot unique index uses `observed_at` and can deduplicate imports only when that time is stable across replays. P1 needs a source report identity or a stable source cutoff, plus a replay test that preserves a distinct later observation with identical totals. [store.py:122](../src/vela/ads/store.py#L122) · [Plan, P1 and reporting contracts](../handoffs/2026-12-01-vela-ads-final-implementation-plan.md)
8. **Major for the pilot plan. The seven-day schedule includes eight billable dates.** The plan says the end date is inclusive and sets it to enable date plus seven. End at 23:59:59 account-local on enable date plus six for seven eligible calendar dates. At the planned $38 maximum daily billed amount, the conservative first-tranche bound is $266 for seven dates or $304 for eight. Use approximately 0.28% throughout for break-even CVR at 500 VND CPC and estimated commission of 178,500 VND per order. The risk table still says 0.45%. Make P2/P6 acceptance separately reject bids above the approved 500 VND pilot maximum and bids at or above the 1,000 VND hard boundary. [Plan, bid and tranche](../handoffs/2026-12-01-vela-ads-final-implementation-plan.md#93-envelope-và-tranche) · [Google campaign date fields](https://developers.google.com/google-ads/api/fields/v26/campaign) · [Google billed spending limits](https://support.google.com/google-ads/answer/10486637/about-spending-limits)
9. **Minor. The error and reporting contracts omit evidence required by the plan.** The parser recognizes the standard `error.details[].errors[].errorCode` shape and the project Test-access rejection. It assumes valid nested containers and otherwise relies mainly on HTTP status, so a customer error such as `authenticationError.CUSTOMER_NOT_FOUND` needs explicit mapping. A bad query currently returns exit 2, even though it is a programming error under the plan's exit-1 rule. Preserve the HTTP request ID, fall back to the GoogleAdsFailure request ID when present, and avoid stale IDs across failed requests. The envelope omits `log`. On-disk incidents use the expected `.local/incidents/ads/<kind>-<scope>.json` pattern but omit `step`, `next_action`, `evidence_ref` and `attempts`. Make the same safe incident data available on disk and in the envelope. Clarify whether the `log` field is nullable. [api.py:78](../src/vela/ads/api.py#L78) · [ads_account.py:119](../scripts/ads_account.py#L119) · [report.py:29](../src/vela/ads/report.py#L29) · [report.py:45](../src/vela/ads/report.py#L45) · [Google Ads error format](https://developers.google.com/google-ads/api/docs/get-started/handle-errors) · [v26 authentication error codes](https://developers.google.com/google-ads/api/reference/rpc/v26/AuthenticationErrorEnum.AuthenticationError)
10. **Minor. Setup and navigation still contain stale instructions.** The Desktop loopback and Web OAuth Playground distinction is correct, and the Python commands name existing scripts. The guide should direct Web users through Playground's own authorization and exchange steps, which are documented by Google. The script's separate copy-code path starts its own authorization request and has yet to demonstrate a working round trip through Playground. Document dependency installation for a clean Python environment and publish the actual unattended test command. Update status and navigation with the verified offline count, pending live P0 acceptance, the supported keepalive invocation and the blocked `ap_run` exit of 2. Align the canonical plan and checklist with the owner's approved 500 VND bid and removal of extra terms gates. [Credential guide:80](ads-credentials-setup.md#bước-5--oauth-client-chọn-đúng-loại) · [status.md:31](status.md#b-vòng-quota-tuần-0712) · [navigation.md:94](navigation.md) · [PLAN.md:62](../PLAN.md) · [vela-checklist.md:107](vela-checklist.md) · [Google Desktop OAuth](https://developers.google.com/identity/protocols/oauth2/native-app) · [Google OAuth Playground](https://developers.google.com/oauthplayground/) · [Google developer-token sunset](https://developers.google.com/google-ads/api/docs/api-policy/developer-token) · [v26.2 release baseline](https://developers.google.com/google-ads/api/docs/sunset-dates)

## Schema, phase boundaries and plan fidelity

- All 21 tables named in plan §5 exist in the separate Ads database. In-memory probes rejected duplicate active bindings independently for `(customer_id, campaign_id)` and for `offer_version_id`. Historical date overlap still needs enforcement where bindings change. `campaign_state` keys on campaign ID alone even though Ari's review calls for customer plus campaign throughout. Resolve the identity contract before P3/P5 writes arrive. The current initialization path also stamps version 1 before inspecting the previous version. Check the existing version first and refuse unsupported future versions. [store.py:79](../src/vela/ads/store.py#L79) · [store.py:212](../src/vela/ads/store.py#L212) · [store.py:280](../src/vela/ads/store.py#L280) · [Ari's plan review](2026-12-01-vela-ads-implementation-plan-review.md#5-make-the-database-and-mutations-recoverable)
- Coverage stores all four planned states and accepted a typo in a probe, so future coverage writers need a constrained enum. P0 makes no missing-date-to-zero calculation. Its CLIs do not open the catalog. Keep the P1 catalog adapter read-only and require complete matching coverage before P4 derives a zero. V2 mentions `report_watermarks` outside the 21-table schema. Define its storage and scope before implementing reporting. The action key column can store distinct supplied keys, while ordering for a repeated A → B after B → A belongs to P6. [store.py:103](../src/vela/ads/store.py#L103) · [store.py:222](../src/vela/ads/store.py#L222) · [Approved data contract](../handoffs/2026-12-01-vela-ads-final-implementation-plan.md#5-hợp-đồng-dữ-liệu)
- The schema has a spend approval table with an optional empty `terms_ref` and no permission gate. P0 contains no pilot bid logic. V2 carries forward the core of Ari's review on restart intents, coverage, offer-level attribution, guard drills and removing scheduled submissions. It does not yet make an observed report with documented scope and a replayable fixture an explicit P1 gate. A working `ap_sync` proves the partnership path, with affiliate reporting still pending. Put heartbeat, operator notification and tested manual pause in the P5 acceptance row, where implementers will see them. [Ari's plan review](2026-12-01-vela-ads-implementation-plan-review.md) · [Approved plan](../handoffs/2026-12-01-vela-ads-final-implementation-plan.md)
- The $39 cap, $19 budget and $31 pause threshold are internally consistent. At 25,500 VND/USD they equal 994,500 VND, 484,500 VND and 790,500 VND. The billed daily bound of $38 is 969,000 VND, the pause threshold is 79.5% of the $39 cap, and the $784 total is 19,992,000 VND. The 13 base engineering days sum correctly across P0 through P6. Keep served cost distinct from billed cost when specifying the guard threshold. [Approved plan](../handoffs/2026-12-01-vela-ads-final-implementation-plan.md) · [Google spending limits](https://support.google.com/google-ads/answer/10486637/about-spending-limits)
- The known `runs` gap is acceptable for side-effect-free `status` if the contract documents an exception. The planned one-row-per-run invariant remains open for operational checks. Wire their rows and reported run IDs together before the scheduler depends on that history. A pending run currently has `exit=0` until finish, so consumers must check `finished_at` or the schema should store a null exit while unfinished. The known P3 validate-only capability probe and implementation of P1 through P7 are within their planned phases. [store.py:269](../src/vela/ads/store.py#L269) · [store.py:312](../src/vela/ads/store.py#L312) · [Approved roadmap](../handoffs/2026-12-01-vela-ads-final-implementation-plan.md#10-lộ-trình-và-nghiệm-thu)

## Claim verification

| # | Claim | Result | Evidence |
|---|---|---|---|
| 1 | 185 tests pass in five runs with no flake | **Verified for this run** | Five fresh Python 3.11.3 processes each reported `Ran 185 tests`, `OK` and exit 0. |
| 2 | Both Ads CLIs emit exactly one JSON object on stdout | **Refuted** | Real `status` and mocked normal account paths parsed as one object. The manual helper emits stdout text and the mocked account timeout emitted zero bytes. Mocked keepalive produced one object with its progress on stderr. |
| 3 | Secrets never reach stdout, incidents or logs | **Refuted** | Synthetic credentials reached the JSON output and incident payload through a refresh exception. Library DEBUG code also logs token-exchange content. |
| 4 | The Ads DB has 21 tables at schema version 1 | **Verified** | `store.counts` reported 21 tables, version 1, zero offers and zero runs. |
| 5 | Current status flags exactly the two named placeholders without reading values | **Refuted as written** | The output lists exactly `GOOGLE_ADS_CUSTOMER_ID` and `GOOGLE_ADS_REFRESH_TOKEN` and discloses no values. The command internally reads the values to classify them. |
| 6 | The focus-mutex regression test is deterministic | **Verified for the reported failure mode** | A held lock and timeout zero exercise the blocked branch without sleeping. The callback now precedes the deadline check. The original timed test also passed all five runs. [runtime_pool.py:79](../scripts/runtime_pool.py#L79) · [test_runtime_optimization.py:413](../tests/test_runtime_optimization.py#L413) |

## Prioritized fixes

1. Replace raw OAuth and REST error text at all output and storage boundaries, and prevent OAuth token-exchange debug logging.
2. Remove `pageSize`, require complete and well-formed Search responses, and verify the v26 wire format with a fixture.
3. Give transport failures stable outcomes, preserve one post-refresh retry, and align CLI JSON, exit statuses and request IDs with the plan.
4. Repair interactive stdout handling and make the credential update atomic and compatible with the reader.
5. Use effective settings for placeholder checks, validate the target and MCC IDs, and report exactly what account access was proved. Then record the plan's read-only child-account and unattended refresh evidence once credentials are configured.
6. Require explicit snapshot and coverage states and a reproducible source-report identity before P1 ingestion.
7. Correct the pilot dates and bid acceptance in the plan, and resolve the remaining reporting, setup and navigation discrepancies before their callers depend on them.

## Missing tests worth adding before P1

- Use Google-shaped HTTP fixtures that reject `pageSize`, verify the exact v26 request and MCC header, follow a next token, and reject cap exhaustion, repeated tokens and malformed success or error bodies. Include a missing response-header request ID with the ID available in the error body.
- Exercise a 401 on the last normal retry, a second 401, a refresh outage, and transport timeouts on reads, validate-only and committed mutations. Assert one send and unknown outcome for an ambiguous committed request. Assert one JSON object and the correct exit status on each account error path.
- Exercise mocked loopback and manual login in JSON mode. Inject synthetic secrets in failures and enable DEBUG in tests that cover OAuth logging. Assert that secrets stay out of stderr, stdout, exceptions and incidents. Test CRLF, exported assignments, concurrency and process-environment overrides using temporary files and isolated test environments.
- Verify strict ten-digit IDs, the requested child versus an MCC response, both binding constraints, allowed coverage states, a replay of one source report, and preservation of a later report with unchanged totals.

The existing tests cover useful behavior such as permission errors, page-token propagation, mutation HTTP 500, validate-only flags, run-row round trips and the mutex callback. The auth tests largely check helper output and configuration shape. The claimed redaction test supplies a harmless error string, so it misses the failure mode above. [test_ads_api.py:149](../tests/test_ads_api.py#L149) · [test_ads_auth.py:14](../tests/test_ads_auth.py#L14)

## Verification output

`python -m unittest discover -s tests -q`. Exact unittest summaries and per-process exit codes are shown below. Fixture progress and temporary filesystem paths are omitted.

```text
Ran 185 tests in 4.873s
OK
Exit 0
Ran 185 tests in 4.702s
OK
Exit 0
Ran 185 tests in 4.492s
OK
Exit 0
Ran 185 tests in 5.077s
OK
Exit 0
Ran 185 tests in 4.668s
OK
Exit 0
```

`python scripts/ads_auth.py status --json`. Output and exit code:

```json
{
  "tool": "ads_auth",
  "run_id": "ads_auth-20261201T162245-e5b3af",
  "at": "2026-12-01T16:22:45Z",
  "ok": 0,
  "total": 7,
  "skipped": 0,
  "scope": {
    "env": "D:\\Mara\\projects\\vela\\.env"
  },
  "results": [
    {
      "variable": "GOOGLE_CLOUD_PROJECT",
      "set": true,
      "placeholder": false
    },
    {
      "variable": "GOOGLE_ADS_API_VERSION",
      "set": true,
      "placeholder": false
    },
    {
      "variable": "GOOGLE_ADS_LOGIN_CUSTOMER_ID",
      "set": true,
      "placeholder": false
    },
    {
      "variable": "GOOGLE_ADS_CUSTOMER_ID",
      "set": true,
      "placeholder": true
    },
    {
      "variable": "GOOGLE_ADS_CLIENT_ID",
      "set": true,
      "placeholder": false
    },
    {
      "variable": "GOOGLE_ADS_CLIENT_SECRET",
      "set": true,
      "placeholder": false
    },
    {
      "variable": "GOOGLE_ADS_REFRESH_TOKEN",
      "set": true,
      "placeholder": true
    }
  ],
  "checkpoint": {
    "missing": [],
    "placeholders": [
      "GOOGLE_ADS_CUSTOMER_ID",
      "GOOGLE_ADS_REFRESH_TOKEN"
    ]
  },
  "incident": {
    "reason": "config",
    "message": "missing or placeholder values",
    "next_action": "run: python scripts/ads_auth.py login"
  }
}
```

```text
Status exit 2
```

Module import smoke test and `store.counts('.local/vela-ads.sqlite3')`:

```text
ok
Import exit 0
{'tables': 21, 'schema_version': 1, 'offers': 0, 'runs': 0}
Counts exit 0
```
