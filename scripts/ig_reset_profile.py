#!/usr/bin/env python
"""Drop a dead Instagram identity and return its GPM profile to a clean state.

Closes every instagram.com tab, clears Instagram cookies/storage through CDP,
retires the stored token and resets the checkpoint so a new token can be bought.
The GPM profile, alias and proxy are kept.
"""

import argparse
import json
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from check_connections import CheckFailed, load_config  # noqa: E402
from ig.browser import clear_instagram_cookies, profile_browser, single_context  # noqa: E402
from ig.state import (  # noqa: E402
    connect_db, ensure_run, load_store, retire_account, update_run,
)


def reset_identity(db, identity_id, drop_token=True, reason="account_unusable"):
    run = ensure_run(db, identity_id)
    token_retired = False
    if drop_token and str(identity_id) in (load_store().get("accounts") or {}):
        token_retired = retire_account(db, identity_id, reason)
    with profile_browser(load_config(), run["profile_id"]) as browser:
        context = single_context(browser)
        pages = [page for page in context.pages
                 if "instagram.com" in (page.url or "")]
        page = pages[0] if pages else context.new_page()
        clear_instagram_cookies(context, page)
        for target in pages:
            if not target.is_closed():
                target.close()
    update_run(
        db, identity_id, stage="not_started", handle=None, token_ref=None,
        token_sha256=None, reason=None, purchase_attempts=0,
    )
    return {
        "identity_id": identity_id,
        "token_retired": token_retired,
        "instagram_tabs_closed": len(pages),
        "profile_id": run["profile_id"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identities", required=True, help="comma list or range, e.g. 39-42")
    parser.add_argument("--keep-token", action="store_true", help="clear browser state but keep the token")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    from sp.state import parse_identities

    results = []
    with closing(connect_db()) as db:
        for identity_id in parse_identities(args.identities):
            try:
                results.append(reset_identity(db, identity_id, drop_token=not args.keep_token))
            except (CheckFailed, Exception) as error:  # noqa: BLE001 - keep the batch alive
                results.append({"identity_id": identity_id,
                                "error": f"{type(error).__name__}: {str(error)[:160]}"})
    if args.json:
        print(json.dumps({"results": results}, ensure_ascii=False, indent=1))
    else:
        for item in results:
            print(item)
    return 0 if all("error" not in item for item in results) else 2


if __name__ == "__main__":
    raise SystemExit(main())
