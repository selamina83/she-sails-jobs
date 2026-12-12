import csv
import datetime as dt
import io
import json
import os
from pathlib import Path
import requests
from collectors import collect_all_jobs
from scripts.tag_with_gemini import tag_new_jobs

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
JOBS_FILE = DATA_DIR / "jobs.json"
EMPLOYERS_FILE = DATA_DIR / "employers.json"
EXCEPTIONS_FILE = DATA_DIR / "exceptions.json"
STATE_FILE = DATA_DIR / "sync_state.json"


def load_employers_from_csv(csv_url: str) -> list[dict]:
    resp = requests.get(csv_url, timeout=30)
    resp.raise_for_status()
    reader = csv.DictReader(io.StringIO(resp.text))
    employers = []
    for row in reader:
        cleaned = {k.strip(): (v or "").strip() for k, v in row.items() if k}
        if cleaned.get("Employer"):
            employers.append(cleaned)
    return employers


def job_uid(job: dict) -> str:
    return f"{job.get('portal_key') or job.get('company')}::{job.get('req_id')}"


def needs_tagging(job: dict) -> bool:
    tags = job.get("tags")
    if not isinstance(tags, dict) or not tags:
        return True
    if "is_relevant_maritime" not in tags or not tags.get("department"):
        return True
    summary = str(tags.get("summary") or "")
    if "(tag error:" in summary:
        return True
    return False


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    csv_url = os.environ.get("EMPLOYERS_CSV_URL", "").strip()
    if not csv_url:
        raise RuntimeError("Missing EMPLOYERS_CSV_URL environment variable.")

    today = dt.date.today().isoformat()
    now_iso = dt.datetime.now(dt.timezone.utc).isoformat()

    employers = load_employers_from_csv(csv_url)
    employers_payload = {
        "updated_at": now_iso,
        "employers": employers,
    }
    EMPLOYERS_FILE.write_text(json.dumps(employers_payload, indent=2), encoding="utf-8")

    enabled_employers = [
        e for e in employers
        if e.get("Scrape Enabled", "").upper() == "TRUE"
    ]

    state = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else {"page_hashes": {}}
    page_hashes = state.get("page_hashes", {})

    existing_jobs = json.loads(JOBS_FILE.read_text(encoding="utf-8")) if JOBS_FILE.exists() else []
    existing_by_uid = {job_uid(j): j for j in existing_jobs}

    collected_jobs, updated_hashes, errors = collect_all_jobs(enabled_employers, page_hashes)
    seen_uids_today = set()
    brand_new_jobs = []
    retag_jobs = []
    retag_uids = set()

    for job in collected_jobs:
        uid = job_uid(job)
        if uid in seen_uids_today:
            continue
        seen_uids_today.add(uid)

        if uid in existing_by_uid:
            prev = existing_by_uid[uid]
            prev["last_seen"] = today
            prev["status"] = "active"
            prev["missing_streak"] = 0
            prev["title"] = job["title"] or prev.get("title", "")
            prev["apply_url"] = job["apply_url"] or prev.get("apply_url", "")
            if needs_tagging(prev) and uid not in retag_uids:
                retag_uids.add(uid)
                retag_jobs.append(prev)
        else:
            job_record = {
                "uid": uid,
                "company": job["company"],
                "portal_key": job["portal_key"],
                "ats": job["ats"],
                "req_id": job["req_id"],
                "title": job["title"],
                "location": job["location"],
                "apply_url": job["apply_url"],
                "first_seen": today,
                "last_seen": today,
                "status": "active",
                "missing_streak": 0,
            }
            existing_by_uid[uid] = job_record
            brand_new_jobs.append(job_record)

    # Also catch active/seen jobs in existing_by_uid that still have missing or error tags
    for uid, rec in existing_by_uid.items():
        if rec.get("status") == "active" and needs_tagging(rec) and uid not in retag_uids:
            retag_uids.add(uid)
            retag_jobs.append(rec)

    # Mark jobs not seen today; archive after 2 consecutive days missing
    for uid, rec in existing_by_uid.items():
        if uid not in seen_uids_today and rec.get("status") == "active":
            streak = int(rec.get("missing_streak", 0)) + 1
            rec["missing_streak"] = streak
            if streak >= 2:
                rec["status"] = "closed"

    jobs_to_tag = brand_new_jobs + retag_jobs
    if jobs_to_tag:
        tag_new_jobs(jobs_to_tag)

    active_jobs = [
        j for j in existing_by_uid.values()
        if j.get("status") == "active"
        and (j.get("tags") or {}).get("is_relevant_maritime", True)
    ]
    active_jobs.sort(key=lambda x: (x.get("first_seen", ""), x.get("uid", "")), reverse=True)

    JOBS_FILE.write_text(json.dumps(active_jobs, indent=2), encoding="utf-8")
    STATE_FILE.write_text(json.dumps({"last_run": now_iso, "page_hashes": updated_hashes}, indent=2), encoding="utf-8")
    EXCEPTIONS_FILE.write_text(json.dumps({
        "updated_at": now_iso,
        "collector_errors": errors,
        "total_active_jobs": len(active_jobs),
        "new_jobs_tagged": len(brand_new_jobs),
        "retagged_jobs": len(retag_jobs),
    }, indent=2), encoding="utf-8")

    print(
        f"Sync complete: {len(active_jobs)} active jobs, "
        f"{len(brand_new_jobs)} new tagged, {len(retag_jobs)} re-tagged, {len(errors)} errors."
    )


if __name__ == "__main__":
    main()
