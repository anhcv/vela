"""Read the verified identity list used by Vela."""

import csv
from pathlib import Path

from check_connections import CheckFailed
from collabs_onboarding import validate_profile


DATA_DIR = Path(__file__).resolve().parents[1] / "data"
FINAL_IDENTITY_LIST = DATA_DIR / "final_identity_list.csv"
FINAL_COLUMNS = (
    "identity_id", "email", "given_name", "family_name", "profile_assigned",
    "date_of_birth", "country", "content_categories", "product_types", "skip_values",
    "instagram_handle", "instagram_token_ref",
)


def read_rows(path, columns):
    rows = {}
    try:
        with path.open(encoding="utf-8-sig", newline="") as source:
            reader = csv.reader(source, strict=True)
            if tuple(next(reader, ())) != columns:
                raise CheckFailed(f"{path.name} has unexpected columns or column order.")
            for number, fields in enumerate(reader, start=2):
                if len(fields) != len(columns) or not fields[0].isascii() or not fields[0].isdigit():
                    raise CheckFailed(f"{path.name} has an invalid identity row at CSV record {number}.")
                try:
                    identity_id = int(fields[0])
                except ValueError:
                    raise CheckFailed(f"{path.name} has an invalid identity ID at CSV record {number}.") from None
                if identity_id < 1 or identity_id in rows:
                    raise CheckFailed(f"{path.name} has an invalid or duplicate identity ID at CSV record {number}.")
                rows[identity_id] = fields
    except (OSError, UnicodeError, csv.Error):
        raise CheckFailed(f"Could not read {path.name} as a UTF-8 identity CSV.") from None
    if not rows:
        raise CheckFailed(f"{path.name} does not contain any identities.")
    return rows


def load_final_profile(path, identity_id, alias):
    fields = read_rows(path, FINAL_COLUMNS).get(identity_id)
    if fields is None:
        raise CheckFailed("The assigned identity is missing from final_identity_list.csv.")
    row = dict(zip(FINAL_COLUMNS, fields))
    skip_values = row["skip_values"].strip().casefold()
    if skip_values not in {"yes", "no", "true", "false"}:
        raise CheckFailed("Set skip_values to yes or no in final_identity_list.csv.")
    return validate_profile({
        "alias": row["email"].strip(),
        "date_of_birth": row["date_of_birth"].strip(),
        "country": row["country"].strip(),
        "content_categories": [label.strip() for label in row["content_categories"].split("|")],
        "product_types": [label.strip() for label in row["product_types"].split("|")],
        "skip_values": skip_values in {"yes", "true"},
    }, alias)
