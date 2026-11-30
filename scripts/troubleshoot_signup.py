"""Check the configured GPM endpoint using the same connection as signup."""
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from check_connections import CheckFailed, check_gpm, gpm_base_url, load_config


def main():
    try:
        config = load_config()
        endpoint = urlsplit(gpm_base_url(config))
        print(f"GPM Local API: {endpoint.hostname}, TCP port {endpoint.port or 80}.")
        print("GPM:", check_gpm(config))
    except HTTPError as error:
        print(f"GPM: HTTP {error.code}; check the configured API path.")
        return 1
    except URLError as error:
        code = getattr(error.reason, "winerror", None) or getattr(error.reason, "errno", None)
        if code in (10013, 13):
            print(f"GPM: socket access denied (code {code}).")
            if os.getenv("CODEX_SANDBOX_NETWORK_DISABLED") == "1":
                print("The Codex sandbox disables command networking in this session. Enable loopback access in the active permission profile and rerun this check.")
            else:
                print("Check which Windows or execution-environment policy denies TCP access for this process.")
        elif code in (10061, 111):
            print(f"GPM: connection refused (code {code}). Check that Local API is enabled and listening on the configured port.")
        else:
            print(f"GPM: local API transport failed (code {code}). Check GPM and its Local API settings.")
        return 1
    except CheckFailed as error:
        print(f"GPM: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
