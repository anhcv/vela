#!/usr/bin/env python
"""Record the AOV a person decides to underwrite for one offer.

set      store an AOV with a note and a source
measure  read the shop's own product catalogue through a real browser and store
         the median price as the AOV
show     read the stored assumption
list     every stored assumption

The engine reads this before it falls back to a page median or to 1,000,000.
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import assumptions, offer, report, store  # noqa: E402

TOOL = "ads_aov"


CURRENCY_VND = {"USD": 25_400, "EUR": 27_500, "GBP": 32_100, "VND": 1}


def summarise_prices(prices, currency: str = "USD") -> dict:
    """Median and spread of a catalogue, in VND, from native prices."""
    values = sorted(float(value) for value in prices if float(value) > 0)
    rate = CURRENCY_VND.get((currency or "USD").upper(), CURRENCY_VND["USD"])
    if not values:
        return {"aov": None, "prices": 0, "source": "browser", "currency": currency}
    middle = len(values) // 2
    median = (values[middle] if len(values) % 2
              else (values[middle - 1] + values[middle]) / 2)
    return {"aov": int(round(median * rate)), "prices": len(values),
            "source": "browser", "currency": currency or "USD",
            "median_native": round(median, 2),
            "min": int(round(values[0] * rate)),
            "max": int(round(values[-1] * rate))}


def measure_with_retry(link: str, identity_id: int, attempts=3) -> dict:
    """Try a few profiles before giving up.

    A GPM profile can close under the page (the proxy recycles, or another worker
    grabs the slot), which surfaces as TargetClosedError. One retry on a different
    identity is usually enough, and it is cheaper than asking a person to look.
    """
    last = {"aov": None, "prices": 0, "source": "browser", "detail": "no attempt"}
    for offset in range(max(1, attempts)):
        try:
            result = measure_through_browser(link, identity_id + offset)
        except Exception as error:  # noqa: BLE001 - a closed page must not crash the run
            last = {"aov": None, "prices": 0, "source": "browser",
                    "detail": (type(error).__name__ + ": " + str(error)[:80]
                               + " on identity " + str(identity_id + offset))}
            continue
        if result.get("aov"):
            return result
        last = result
    return last


def measure_through_browser(link: str, identity_id: int, profile_id=None) -> dict:
    """Open the store in a real browser and read its own product catalogue.

    A browser is the only reliable reader here: Shopify answers 429 to plain HTTP
    from this machine, but the store's own page can fetch its catalogue with the
    session and user agent the shop expects.
    """
    sys.path.insert(0, str(ROOT / "scripts"))
    from check_connections import load_config
    from ig import browser as browser_helper
    from ap import state

    if not profile_id:
        with state.open_catalog() as db:
            profile_id = state.identity(identity_id)["profile_id"]
    config = load_config()
    url = str(link)
    # The runtime stops any profile it considers finished. Without this lease a
    # background sweep would reclaim the browser mid-read and the page would
    # close under us - which is exactly the TargetClosedError we saw.
    from runtime_pool import LockBusy, ProfileLease

    try:
        lease = ProfileLease(profile_id).acquire(timeout=60)
    except LockBusy as error:
        raise RuntimeError("profile_busy: " + str(error)[:80]) from None
    try:
        return _read_catalogue(browser_helper, config, profile_id, url)
    finally:
        lease.release()


# A shop sells some products far more than others, so the catalogue median is not
# what a customer pays. Shopify's own best-selling sort is the closest public
# signal: take the first products in that order and read their real prices.
BESTSELLER_SCRIPT = """async () => {
  const out = {handles: [], prices: [], currency: null, source: null};
  try {
    const r = await fetch('/collections/all?sort_by=best-selling');
    if (r.ok) {
      const html = await r.text();
      const re = /\/products\/([a-z0-9][a-z0-9-]*)/g;
      const seen = new Set();
      let m;
      while ((m = re.exec(html)) !== null && out.handles.length < 20) {
        if (!seen.has(m[1])) { seen.add(m[1]); out.handles.push(m[1]); }
      }
    }
  } catch (e) { out.error = String(e); }
  for (const handle of out.handles) {
    try {
      const pr = await fetch('/products/' + handle + '.js');
      if (!pr.ok) { continue; }
      const data = await pr.json();
      if (data && data.price) { out.prices.push(data.price / 100); }
      if (!out.currency && data && data.currency) { out.currency = data.currency; }
    } catch (e) { /* one product must not stop the sweep */ }
  }
  out.source = out.prices.length ? 'bestsellers' : null;
  return JSON.stringify(out);
}"""


def _read_catalogue(browser_helper, config, profile_id, url) -> dict:
    import json as jsonlib

    with browser_helper.profile_browser(config, profile_id) as browser:
        context = browser.contexts[0]
        page = context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(1200)
            popular = page.evaluate(BESTSELLER_SCRIPT)
            raw = page.evaluate(
                "async () => { const r = await fetch('/products.json?limit=250');"
                " return r.ok ? await r.text() : 'STATUS:' + r.status; }")
        finally:
            page.close()
    try:
        best = jsonlib.loads(popular) if str(popular).startswith("{") else {}
    except ValueError:
        best = {}
    if best.get("prices"):
        result = summarise_prices(best["prices"], best.get("currency") or "USD")
        result["source"] = "bestsellers"
        result["handles"] = len(best.get("handles") or [])
        return result
    if not str(raw).startswith("{"):
        return {"aov": None, "prices": 0, "source": "browser", "detail": str(raw)[:60]}
    data = jsonlib.loads(raw)
    prices, currency = [], ""
    for product in data.get("products") or []:
        for variant in product.get("variants") or []:
            try:
                prices.append(float(variant.get("price")))
            except (TypeError, ValueError):
                continue
        currency = currency or str(product.get("presentment_currency") or "")
    result = summarise_prices(prices, currency)
    result["source"] = "catalogue_median"
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["set", "measure", "show", "list"])
    parser.add_argument("--profile", help="GPM profile id used to open the store")
    parser.add_argument("--identity", type=int, default=1,
                        help="identity whose profile is reused for the measure (default 1)")
    parser.add_argument("--offer", help="offer id or partnership id")
    parser.add_argument("--aov-vnd", type=int, help="average order value in VND")
    parser.add_argument("--note", default="", help="why this number")
    parser.add_argument("--source", default="operator")
    parser.add_argument("--db", help="Ads database path")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    started = report.timestamp()
    code = 0
    connection = None
    try:
        if args.command == "measure":
            if not args.offer:
                parser.error("measure needs --offer")
            connection = store.connect(Path(args.db) if args.db else store.DEFAULT_PATH,
                                       init=True)
            item = offer.load_offer(connection, args.offer, require_commission=False)
            measured = (measure_through_browser(item["link"], args.identity,
                                               args.profile) if args.profile
                        else measure_with_retry(item["link"], args.identity))
            if not measured.get("aov"):
                raise assumptions.AssumptionError(
                    "measure_failed",
                    "The store catalogue returned no price; record one with set.")
            entry = assumptions.set_aov(
                item["offer_id"], measured["aov"], source="browser",
                note=("median of " + str(measured["prices"]) + " product prices ("
                      + str(measured["min"]) + "-" + str(measured["max"]) + ", currency "
                      + str(measured.get("currency") or "?") + ")"),
                now=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
            results = [{"offer_id": item["offer_id"], "brand": item.get("brand_name"),
                        "measured": measured, **entry}]
        elif args.command == "set":
            if not (args.offer and args.aov_vnd):
                parser.error("set needs --offer and --aov-vnd")
            connection = store.connect(Path(args.db) if args.db else store.DEFAULT_PATH,
                                       init=True)
            item = offer.load_offer(connection, args.offer, require_commission=False)
            entry = assumptions.set_aov(
                item["offer_id"], args.aov_vnd, note=args.note, source=args.source,
                now=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
            results = [{"offer_id": item["offer_id"],
                        "brand": item.get("brand_name"), **entry}]
        elif args.command == "show":
            if not args.offer:
                parser.error("show needs --offer")
            results = [{"offer": args.offer,
                        "assumption": assumptions.get_aov(args.offer)}]
        else:
            results = [{"offer_id": key, **value}
                       for key, value in sorted(assumptions.load().items())]
        payload = report.envelope(TOOL, ok=1, total=len(results), results=results)
    except (assumptions.AssumptionError, offer.OfferError) as error:
        payload = report.envelope(
            TOOL, scope={"offer": args.offer or ""},
            incident={"reason": getattr(error, "code", "aov"), "message": str(error)[:300],
                      "next_action": "pass a positive AOV in VND", "attempts": 1})
        code = 1
    finally:
        if connection is not None:
            connection.close()
    payload["run"] = report.record_run(TOOL, args.offer or args.command, code,
                                       {"ok": payload.get("ok")}, started)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
