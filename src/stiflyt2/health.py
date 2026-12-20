"""Whether what runs by itself has run: the nightly check of the sources, and the copy of what is yours.

Read by the page, so that whoever works in it gets to know when a night has
gone wrong; and sent, where a way to send is set up (`alert`), so that it is
known without opening the page.

A source that could not be reached (a service down or too busy) is asked again
the next night: it is only warned of when it has not caught up by itself.
"""
from __future__ import annotations

import json
import re
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

from psycopg.rows import dict_row

from stiflyt2.say import later, tx

LATE = timedelta(hours=30)      # a nightly job not heard from for this long has missed a night
FULL = 0.85                     # warned of when the disk the data is on is fuller than this: a full disk stops it all


def _rows(conn, sql: str, params: dict) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(sql, params).fetchall()


def _ago(then: datetime, now: datetime) -> str:
    hours = (now - then).total_seconds() / 3600
    return tx("{0} hours", f"{hours:.0f}") if hours < 72 else tx("{0} days", f"{hours / 24:.0f}")


# The nightly jobs, as they name themselves when one fails (`stiflyt2 feedback failed`): said in the page's language.
JOBS = (later("nightly check of the sources"), later("nightly copy"), later("nightly copy to the bucket"),
        later("nightly alert"), later("nightly heights"), later("the planner's network"), later("the tracks' check"),
        later("the trail base"), later("copy of the day"), later("the viewer"))


def status(conn, backups: Path, now: datetime | None = None) -> dict:
    """When the sources were last checked and a copy last written, and what there is to warn of, in sentences."""
    now = now or datetime.now(UTC)
    database = conn.info.dbname
    warnings = []
    checked, = _rows(conn, """
        SELECT max(finished_at) AS at,
               count(*) FILTER (WHERE outcome IN ('error', 'rejected')
                                AND finished_at > now() - make_interval(hours => 30))::int AS failed
        FROM import_control.check_log""", {})
    if checked["at"] is None:
        warnings.append(tx("The sources have never been checked for news: the nightly check is not running."))
    elif now - checked["at"] > LATE:
        warnings.append(tx("The sources were last checked for news {0} ago: the nightly check is not running.",
                           _ago(checked['at'], now)))
    elif checked["failed"]:
        bad = _rows(conn, """
            SELECT DISTINCT ON (source_key, scope) source_key, scope, outcome, left(detail, 200) AS detail
            FROM import_control.check_log WHERE finished_at > now() - make_interval(hours => 30)
            ORDER BY source_key, scope, finished_at DESC""", {})
        bad = [b for b in bad if b["outcome"] in ("error", "rejected")]
        if bad and bad[0]["outcome"] == "rejected":
            # A delivery that was refused: said as what it means for the one who works here, and without
            # the way round the check, which is for whoever looks after the server to decide on.
            why = (bad[0]["detail"] or "").split("; set STIFLYT2_")[0]
            warnings.append(tx("A new delivery of {0} was refused last night, as it looks faulty ({1}). The one before it "
                               "is still in use, and nothing of yours is changed.", bad[0]['source_key'], why)
                            + (" " + tx("{0} more of the sources could not be checked.", len(bad) - 1) if len(bad) > 1 else ""))
        elif bad:
            warnings.append(tx("The nightly check failed for {0} of the sources, first {1} {2}: {3}",
                               len(bad), bad[0]['source_key'], bad[0]['scope'], bad[0]['detail']))
    if checked["at"] is not None:
        warnings += _not_caught_up(conn, now)
    copies = sorted(backups.glob(f"overlay-{database}-*.dump")) if backups.is_dir() else []
    copied = datetime.fromtimestamp(copies[-1].stat().st_mtime, UTC) if copies else None
    if copied is None:
        warnings.append(tx("No copy of your places and routes has been written: the nightly copy is not running."))
    elif now - copied > LATE:
        warnings.append(tx("The last copy of your places and routes is {0} old: the nightly copy is not running.",
                           _ago(copied, now)))
    disk = shutil.disk_usage(backups if backups.is_dir() else Path("."))
    if disk.used / disk.total > FULL:
        warnings.append(tx("The disk is {0} % full: {1} GB free. When it is full, nothing can be changed or copied.",
                           round(100 * disk.used / disk.total), round(disk.free / 1e9, 1)))
    for job in _rows(conn, """
            SELECT what, message, at FROM feedback.entry
            WHERE through = 'job' AND kind = 'failed' AND seen_at IS NULL ORDER BY id DESC LIMIT 3""", {}):
        warnings.append(tx("The {0} failed on {1}: {2}", tx(job['what']), f"{job['at']:%-d.%-m. %H:%M}", job['message'][:200]))
    return {"checked_at": checked["at"], "copied_at": copied, "copies": len(copies), "warnings": warnings}


def _not_caught_up(conn, now: datetime) -> list[str]:
    """Sources last not reached, that have gone a day past their time without being reached since."""
    from stiflyt2.importer.refresh import EVERY_DAYS

    said = []
    for r in _rows(conn, """
            SELECT DISTINCT ON (source_key, scope) source_key, scope, outcome, left(detail, 200) AS detail,
                   (SELECT max(o.finished_at) FROM import_control.check_log o WHERE o.source_key = c.source_key
                      AND o.scope = c.scope AND o.outcome IN ('unchanged', 'imported')) AS reached
            FROM import_control.check_log c ORDER BY source_key, scope, finished_at DESC""", {}):
        if r["outcome"] != "unreached":
            continue
        if r["reached"] is not None and now - r["reached"] <= timedelta(days=EVERY_DAYS.get(r["source_key"], 1) + 1):
            continue
        since = tx("for {0}", _ago(r['reached'], now)) if r["reached"] else tx("since it was first loaded")
        said.append(tx("{0} {1} has not been reached {2} ({3}). What was fetched before is still in use, and it is "
                       "asked again every night.", r['source_key'], r['scope'], since, r['detail']))
    return said


SUBJECT = "Stiflyt v2: something to look at"


def send(text: str, subject: str = SUBJECT) -> list[str]:
    """Send a text by every way that is set up: to a web address, by e-mail, or both. Says where it went
    (nowhere when no way is set up). Raises when a way is set up and sending by it fails."""
    from stiflyt2.config import settings

    ways = []
    if settings.alert_url:
        import httpx

        httpx.post(settings.alert_url, content=text.encode(), headers={"Title": subject}, timeout=30).raise_for_status()
        ways.append(settings.alert_url.split("//")[-1].split("/")[0])
    if settings.alert_to and settings.smtp_host:
        import smtplib
        from email.message import EmailMessage

        mail = EmailMessage()
        mail["Subject"], mail["From"], mail["To"] = subject, settings.alert_from or settings.smtp_user, settings.alert_to
        mail.set_content(text)
        with (smtplib.SMTP_SSL if settings.smtp_port == 465 else smtplib.SMTP)(settings.smtp_host, settings.smtp_port,
                                                                                timeout=30) as smtp:
            if settings.smtp_port != 465:
                smtp.starttls()
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(mail)
        ways.append(settings.alert_to)
    return ways


def alert(warnings: list[str], state: Path, now: datetime | None = None) -> str:
    """Send what there is to warn of to whoever is set up to hear it: by e-mail, to a web address, or both.

    The same warning is sent at most once in 20 hours (the numbers in it, as hours ago, may differ).
    Says in a sentence what was done. Raises when a way to send is set up and sending fails.
    """
    from stiflyt2.config import settings

    now = now or datetime.now(UTC)
    def key(w: str) -> str:
        return re.sub(r"\d+", "#", w)
    sent = json.loads(state.read_text()) if state.is_file() else {}
    sent = {k: at for k, at in sent.items() if now - datetime.fromisoformat(at) < timedelta(hours=20)}
    new = [w for w in warnings if key(w) not in sent]
    if not new:
        return "nothing to send" if not warnings else "nothing new to send: the same was sent within 20 hours"
    where = f"\n\n{settings.public_url}" if settings.public_url else ""
    ways = send("\n\n".join(new) + where)
    if not ways:
        return (f"{len(new)} to warn of, not sent: no way to send is set up "
                "(STIFLYT2_ALERT_TO with STIFLYT2_SMTP_HOST, or STIFLYT2_ALERT_URL)")
    sent.update({key(w): now.isoformat() for w in new})
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text(json.dumps(sent, indent=1))
    return f"sent {len(new)} to warn of to {', '.join(ways)}"
