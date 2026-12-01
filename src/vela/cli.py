import argparse
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from . import applystore, catalog, policy, store


def parser():
    root = argparse.ArgumentParser(description="Vela offline affiliate operations (VND)")
    root.add_argument("--db", default=".local/vela.sqlite3", help="SQLite database path")
    sub = root.add_subparsers(dest="command", required=True)
    for name in ("init", "status", "pause", "resume"):
        sub.add_parser(name)
    sub.add_parser("import-catalog", help="Import brand_name,application_url,external_id CSV").add_argument("file")
    enrich = sub.add_parser("enrich-catalog", help="Upsert the full workbook metadata CSV")
    enrich.add_argument("file")
    sub.add_parser("catalog-audit", help="Coverage, policy and apply-state counts")
    screen = sub.add_parser("policy-scan", help="Classify brands against the Google Ads policy screen")
    screen.add_argument("--dry-run", action="store_true", help="report without writing")
    screen.add_argument("--limit", type=int)
    screen.add_argument("--only", choices=[policy.ALLOWED, policy.RESTRICTED, policy.PROHIBITED, policy.UNKNOWN])
    desc = sub.add_parser("policy-description-scan",
                          help="Re-screen brands using the description captured by survey")
    desc.add_argument("--dry-run", action="store_true")
    desc.add_argument("--limit", type=int)
    sync = sub.add_parser("sync-creators", help="Mirror eligible identities into creators")
    sync.add_argument("--identity-db", default=".local/vela-identities.sqlite3")
    sync.add_argument("--identity-csv", default="data/final_identity_list.csv")
    sync.add_argument("--all", action="store_true", help="include identities without a connected Instagram")
    sync.add_argument("--identities", help="comma list or range, e.g. 2-5,11")
    sub.add_parser("creators", help="List creators with application and quota counters")
    quota = sub.add_parser("quota", help="Local rolling-week application quota for one identity")
    quota.add_argument("identity_id", type=int)
    sub.add_parser("cohorts", help="Approval outcomes by first recorded submission day (Vietnam time)")
    brands = sub.add_parser("brands", help="List programs with their local IDs")
    brands.add_argument("--limit", type=int, default=20)
    brands.add_argument("--search", default="", help="Literal substring of name or ID")
    brands.add_argument("--policy", choices=[policy.ALLOWED, policy.RESTRICTED, policy.PROHIBITED, policy.UNKNOWN])
    creator = sub.add_parser("register", help="Register a creator with a reference to their authorization")
    creator.add_argument("creator")
    creator.add_argument("consent_ref")
    terms = sub.add_parser("terms", help="Record reviewed paid-media permission for a program")
    terms.add_argument("brand")
    terms.add_argument("permission", choices=store.MEDIA)
    terms.add_argument("evidence_ref")
    app = sub.add_parser("application", help="Record the observed state of a partnership")
    app.add_argument("creator")
    app.add_argument("brand")
    app.add_argument("state", choices=sorted(store.STATES))
    app.add_argument("--link", default="")
    app.add_argument("--origin", default="")
    app.add_argument("--partnership-id")
    app.add_argument("--provider-status", default="")
    app.add_argument("--evidence", default="")
    ledger = sub.add_parser("ledger", help="Record one externally identified, confirmed VND event")
    ledger.add_argument("event_id")
    ledger.add_argument("creator")
    ledger.add_argument("brand")
    ledger.add_argument("kind", choices=store.KINDS)
    ledger.add_argument("amount", type=int)
    ledger.add_argument("day", help="Effective accounting date YYYY-MM-DD")
    ledger.add_argument("--sale", help="Original commission event ID for a refunded commission")
    report = sub.add_parser("report", help="Portfolio contribution after ads and operating KPIs")
    report.add_argument("--since")
    report.add_argument("--until")
    report.add_argument("--by-partnership", action="store_true", help="Break down profit and sale counts")
    show = sub.add_parser("partnerships", help="List recorded applications for a creator")
    show.add_argument("creator")
    show.add_argument("--show-links", action="store_true", help="Include the recorded affiliate URLs")
    links = sub.add_parser("links", help="Affiliate links ready for the Ads module")
    links.add_argument("--creator")
    draft = sub.add_parser("draft", help="Preview survey answers from an operator-reviewed facts file")
    draft.add_argument("creator")
    draft.add_argument("brand")
    draft.add_argument("--input", required=True, help="JSON file containing questions[] and facts{}")
    sub.add_parser("dashboard", help="Machine-readable dashboard data")
    return root


def draft(db, args):
    store.require_pair(db, args.creator, args.brand)
    data = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("Expected JSON object with questions and facts.")
    questions, facts = data.get("questions"), data.get("facts")
    if not isinstance(questions, list) or not questions or not isinstance(facts, dict):
        raise ValueError("Expected nonempty questions list and facts object.")
    answers = []
    for question in questions:
        question = store.required(question, "survey question")
        answer = facts.get(question)
        if answer is not None:
            answer = store.required(answer, "verified answer")
        answers.append({"question": question, "answer": answer,
                        "state": "verify_before_use" if answer else "needs_creator_input"})
    return {"creator": args.creator, "brand": args.brand, "answers": answers, "submitted": False}


def parse_identities(text):
    values = []
    for chunk in str(text).split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if "-" in chunk:
            start, _, end = chunk.partition("-")
            values.extend(range(int(start), int(end) + 1))
        else:
            values.append(int(chunk))
    return sorted(set(values))


def action(db, args):
    cmd = args.command
    if cmd in {"pause", "resume"}:
        db.execute("UPDATE settings SET paused=? WHERE id=1", (cmd == "pause",))
        return {"paused": cmd == "pause"}
    paused = bool(db.execute("SELECT paused FROM settings WHERE id=1").fetchone()[0])
    if cmd in {"init", "status"}:
        return {"schema_version": db.execute("PRAGMA user_version").fetchone()[0], "paused": paused, "currency": "VND",
                "brands": db.execute("SELECT count(*) FROM brands").fetchone()[0],
                "creators": db.execute("SELECT count(*) FROM creators").fetchone()[0],
                "applications": db.execute("SELECT count(*) FROM applications").fetchone()[0]}
    if cmd == "catalog-audit":
        return catalog.audit(db)
    if cmd == "creators":
        return applystore.creators(db, only_ready=True)
    if cmd == "quota":
        return applystore.quota(db, args.identity_id)
    if cmd == "dashboard":
        return applystore.dashboard(db)
    if cmd == "report":
        return store.report(db, args.since, args.until, args.by_partnership)
    if cmd == "cohorts":
        rows = db.execute("""WITH pairs AS (
            SELECT creator_id,brand_id,
                   min(CASE WHEN state='submitted' THEN recorded_at END) AS submitted,
                   max(CASE WHEN state='approved' AND has_link=1 THEN 1 ELSE 0 END) AS got_link
            FROM application_history GROUP BY creator_id,brand_id)
            SELECT date(submitted,'+7 hours') AS submitted_day_vn, count(*) AS submitted_pairs,
                   sum(got_link) AS ever_approved_with_link,
                   round(100.0*sum(got_link)/count(*),2) AS approved_link_percent
            FROM pairs WHERE submitted IS NOT NULL GROUP BY submitted_day_vn ORDER BY submitted_day_vn""")
        return [dict(row) for row in rows]
    if cmd == "partnerships":
        result = []
        for row in db.execute("""SELECT a.brand_id,b.name,a.state,a.link,b.paid_media
                              FROM applications a JOIN brands b ON a.brand_id=b.id
                              WHERE creator_id=? ORDER BY b.name,a.brand_id""", (args.creator,)):
            item = dict(row)
            if not args.show_links:
                item["has_link"] = bool(item.pop("link"))
            result.append(item)
        return result
    if cmd == "links":
        return applystore.links(db, args.creator)
    if cmd == "brands":
        if not 1 <= args.limit <= 500:
            raise ValueError("limit must be from 1 to 500.")
        query = """SELECT id, name, application_url, paid_media, product_category,
                          policy_status FROM brands
                   WHERE (instr(lower(name),lower(?))>0 OR instr(lower(id),lower(?))>0)"""
        params = [args.search, args.search]
        if args.policy:
            query += " AND policy_status=?"
            params.append(args.policy)
        query += " ORDER BY name,id LIMIT ?"
        params.append(args.limit)
        return [dict(row) for row in db.execute(query, params)]
    if cmd == "draft":
        return draft(db, args)
    if paused:
        raise ValueError("Vela is paused. Read-only commands remain available.")
    if cmd == "import-catalog":
        return store.catalog(db, args.file)
    if cmd == "enrich-catalog":
        return catalog.enrich(db, args.file)
    if cmd == "policy-scan":
        return catalog.policy_scan(db, apply_changes=not args.dry_run, limit=args.limit,
                                   only=args.only)
    if cmd == "policy-description-scan":
        return catalog.policy_description_scan(db, apply_changes=not args.dry_run,
                                               limit=args.limit)
    if cmd == "sync-creators":
        selected = parse_identities(args.identities) if args.identities else None
        return applystore.sync_creators(db, args.identity_db, args.identity_csv,
                                        only_ready=not args.all, identity_ids=selected)
    if cmd == "register":
        return store.register(db, args.creator, args.consent_ref)
    if cmd == "terms":
        evidence = store.required(args.evidence_ref, "terms evidence reference")
        updated = db.execute("UPDATE brands SET paid_media=?, evidence_ref=? WHERE id=?",
                             (args.permission, evidence, args.brand))
        if not updated.rowcount:
            raise ValueError("Unknown brand ID.")
        return {"brand": args.brand, "paid_media": args.permission}
    if cmd == "application":
        return store.application(db, args.creator, args.brand, args.state, args.link,
                                 origin=args.origin, partnership_id=args.partnership_id,
                                 evidence_ref=args.evidence,
                                 provider_status=args.provider_status)
    if cmd == "ledger":
        return store.ledger(db, args.event_id, args.creator, args.brand, args.kind,
                            args.amount, args.day, args.sale)
    raise ValueError("Unknown command.")


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        with closing(store.connect(args.db, init=args.command == "init")) as db, db:
            # All state checks, duplicate checks, and writes belong to the same transaction.
            reads = {"report", "status", "init", "brands", "draft", "partnerships", "cohorts",
                     "catalog-audit", "creators", "quota", "dashboard", "links"}
            db.execute("BEGIN" if args.command in reads else "BEGIN IMMEDIATE")
            result = action(db, args)
        print(json.dumps(result, ensure_ascii=True, indent=2))
    except (ValueError, OSError, sqlite3.Error, UnicodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=True), file=sys.stderr)
        return 1
    return 0
