import hashlib
from collectors.json_ats import (
    collect_bamboohr,
    collect_greenhouse,
    collect_lever,
    collect_workable,
    collect_smartrecruiters,
    collect_workday,
)
from collectors.static_html import collect_static_page
from collectors.browser_ats import collect_browser_batch

JSON_COLLECTORS = {
    "BambooHR": collect_bamboohr,
    "Greenhouse": collect_greenhouse,
    "Lever": collect_lever,
    "Workable": collect_workable,
    "SmartRecruiters": collect_smartrecruiters,
    "Workday": collect_workday,
}

def collect_all_jobs(enabled_employers: list[dict], prev_hashes: dict | None = None):
    prev_hashes = dict(prev_hashes or {})
    updated_hashes = dict(prev_hashes)
    all_jobs: list[dict] = []
    errors: list[dict] = []
    browser_queue: list[dict] = []

    for emp in enabled_employers:
        company = emp.get("Employer", "")
        pkey = emp.get("Portal Key", "") or company
        ats = (emp.get("ATS") or "").strip()
        career_url = (emp.get("Career URL") or emp.get("Website") or "").strip()

        if ats in JSON_COLLECTORS:
            try:
                rows = JSON_COLLECTORS[ats](emp)
                all_jobs.extend(rows)
                sig = hashlib.sha256(repr(sorted((r["req_id"], r["title"]) for r in rows)).encode()).hexdigest()[:16]
                updated_hashes[pkey] = sig
            except Exception as exc:
                errors.append({
                    "company": company,
                    "portal_key": pkey,
                    "ats": ats,
                    "url": career_url,
                    "error": str(exc)[:200],
                })
        elif ats == "Static":
            try:
                rows = collect_static_page(emp)
                all_jobs.extend(rows)
                sig = hashlib.sha256(repr(sorted((r["req_id"], r["title"]) for r in rows)).encode()).hexdigest()[:16]
                updated_hashes[pkey] = sig
            except Exception as exc:
                errors.append({
                    "company": company,
                    "portal_key": pkey,
                    "ats": ats,
                    "url": career_url,
                    "error": str(exc)[:200],
                })
        else:
            browser_queue.append(emp)

    if browser_queue:
        b_jobs, b_errors = collect_browser_batch(browser_queue, max_concurrency=4)
        all_jobs.extend(b_jobs)
        errors.extend(b_errors)
        for j in b_jobs:
            pk = j.get("portal_key") or j.get("company")
            if pk:
                updated_hashes[pk] = hashlib.sha256(f"{j.get('req_id')}|{j.get('title')}".encode()).hexdigest()[:16]

    return all_jobs, updated_hashes, errors
