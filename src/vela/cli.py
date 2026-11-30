import argparse
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from . import store


def parser():
    root = argparse.ArgumentParser(description="Vela offline affiliate operations (VND)")
    root.add_argument("--db", default=".local/vela.sqlite3", help="SQLite database path")
    sub = root.add_subparsers(dest="command", required=True)
    for name in ("init", "status", "pause", "resume"):
        sub.add_parser(name)
    sub.add_parser("import-catalog", help="Import brand_name,application_url,external_id CSV").add_argument("file")
    sub.add_parser("cohorts", help="Approval outcomes by first recorded submission day (Vietnam time)")
    brands = sub.add_parser("brands", help="List programs with their local IDs")
    brands.add_argument("--limit", type=int, default=20)
    brands.add_argument("--search", default="", help="Literal substring of name or ID")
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
    draft = sub.add_parser("draft", help="Preview survey answers from an operator-reviewed facts file")
    draft.add_argument("creator")
    draft.add_argument("brand")
    draft.add_argument("--input", required=True, help="JSON file containing questions[] and facts{}")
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
    if cmd == "brands":
        if not 1 <= args.limit <= 500:
            raise ValueError("limit must be from 1 to 500.")
        return [dict(row) for row in db.execute(
            """SELECT id, name, application_url, paid_media FROM brands
               WHERE instr(lower(name),lower(?))>0 OR instr(lower(id),lower(?))>0
               ORDER BY name,id LIMIT ?""", (args.search, args.search, args.limit))]
    if cmd == "draft":
        return draft(db, args)
    if paused:
        raise ValueError("Vela is paused. Read-only commands remain available.")
    if cmd == "import-catalog":
        return store.catalog(db, args.file)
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
        return store.application(db, args.creator, args.brand, args.state, args.link)
    if cmd == "ledger":
        return store.ledger(db, args.event_id, args.creator, args.brand, args.kind,
                            args.amount, args.day, args.sale)
    raise ValueError("Unknown command.")


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        with closing(store.connect(args.db, init=args.command == "init")) as db, db:
            # All state checks, duplicate checks, and writes belong to the same transaction.
            reads = {"report", "status", "init", "brands", "draft", "partnerships", "cohorts"}
            db.execute("BEGIN" if args.command in reads else "BEGIN IMMEDIATE")
            result = action(db, args)
        print(json.dumps(result, ensure_ascii=True, indent=2))
    except (ValueError, OSError, sqlite3.Error, UnicodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=True), file=sys.stderr)
        return 1
    return 0
