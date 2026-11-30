"""One function per deterministic step, wrapping the signup engine."""

from contextlib import contextmanager, redirect_stdout
from io import StringIO
import sys
from types import SimpleNamespace
from urllib.request import ProxyHandler, build_opener

from check_connections import CheckFailed, NoRedirect, gpm_base_url, load_config, parse_evomi

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
import shopify_signup as engine


@contextmanager
def captured():
    buffer = StringIO()
    with redirect_stdout(buffer):
        yield buffer


def prepare_identity(db, identity_id):
    """Allocate the GPM profile when missing and open the signup tab."""
    row = db.execute("SELECT profile_id FROM identity WHERE id = ?", (identity_id,)).fetchone()
    if row is None:
        raise CheckFailed("The requested identity is missing from the local list.")
    if row["profile_id"]:
        return row["profile_id"]
    from prepare_shopify_pilot import ensure_profile, initialize, open_signup

    initialize(db)
    config = load_config()
    base = gpm_base_url(config)
    if not base.endswith("/api/v1"):
        raise CheckFailed("The Shopify pilot requires the GPM v1 endpoints.")
    proxy = parse_evomi(config.get("VELA_PROXY_URL", ""))
    opener = build_opener(ProxyHandler({}), NoRedirect())
    profile_id = ensure_profile(db, opener, base, proxy, identity_id)
    open_signup(opener, base, profile_id)
    return profile_id


def _action(db, identity_id, action, **extra):
    with captured() as output:
        engine.run_action(db, SimpleNamespace(action=action, identity=identity_id, **extra))
    return output.getvalue().strip()


def advance_signup(db, identity_id, seconds=120, create_account=True):
    """Prefill, open trial, create account, watch mail, then try Collabs."""
    with captured() as output:
        engine.resume_signup(db, identity_id, seconds, True, create_account)
    return output.getvalue().strip()


def prefill_identity(db, identity_id):
    return _action(db, identity_id, "prefill")


def start_trial(db, identity_id, accept_bundled_marketing=True):
    return _action(db, identity_id, "start-trial", accept_bundled_marketing=accept_bundled_marketing)


def retry_trial(db, identity_id):
    return _action(db, identity_id, "retry-trial")


def create_account(db, identity_id):
    return _action(db, identity_id, "create-account")


def reconcile_account(db, identity_id):
    return _action(db, identity_id, "reconcile-account")


def retry_account(db, identity_id):
    return _action(db, identity_id, "retry-account")


def verify_email(db, identity_id, reopen=False):
    return _action(db, identity_id, "verify-email", reopen=reopen)


def wait_email(db, identity_id, seconds=120):
    return _action(db, identity_id, "wait-email", seconds=seconds)


def run_collabs(db, identity_id):
    return _action(db, identity_id, "collabs")
