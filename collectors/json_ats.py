from urllib.parse import urljoin
from collectors.common import make_job, safe_get_json, safe_post_json, extract_host_slug

def collect_bamboohr(emp: dict) -> list[dict]:
    company = emp["Employer"]
    pkey = emp["Portal Key"]
    career_url = emp["Career URL"]
    subdomain = pkey.split(".")[0]
    url = f"https://{subdomain}.bamboohr.com/careers/list"
    data = safe_get_json(url)
    rows = data.get("result") if isinstance(data, dict) else (data or [])
    out = []
    for r in rows:
        jid = r.get("id") or r.get("jobOpeningId") or ""
        title = r.get("jobOpeningName") or r.get("title") or ""
        loc = ", ".join(filter(None, [
            (r.get("location") or {}).get("city"),
            (r.get("location") or {}).get("state"),
        ]))
        apply_url = r.get("applyUrl") or f"https://{subdomain}.bamboohr.com/careers/{jid}"
        if title:
            out.append(make_job(company, pkey, "BambooHR", jid, title, loc, apply_url))
    return out

def collect_greenhouse(emp: dict) -> list[dict]:
    company = emp["Employer"]
    pkey = emp["Portal Key"]
    slug = extract_host_slug(emp["Career URL"]) or pkey.split("/")[-1]
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"
    data = safe_get_json(url) or {}
    out = []
    for j in data.get("jobs", []):
        jid = j.get("id")
        title = j.get("title")
        loc = (j.get("location") or {}).get("name", "")
        apply_url = j.get("absolute_url") or emp["Career URL"]
        if title:
            out.append(make_job(company, pkey, "Greenhouse", jid, title, loc, apply_url))
    return out

def collect_lever(emp: dict) -> list[dict]:
    company = emp["Employer"]
    pkey = emp["Portal Key"]
    slug = extract_host_slug(emp["Career URL"]) or pkey.split("/")[-1]
    url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
    data = safe_get_json(url) or []
    out = []
    for j in data:
        jid = j.get("id")
        title = j.get("text")
        loc = ((j.get("categories") or {}).get("location")) or ""
        apply_url = j.get("hostedUrl") or emp["Career URL"]
        if title:
            out.append(make_job(company, pkey, "Lever", jid, title, loc, apply_url))
    return out

def collect_workable(emp: dict) -> list[dict]:
    company = emp["Employer"]
    pkey = emp["Portal Key"]
    slug = extract_host_slug(emp["Career URL"]) or pkey.split("/")[-1]
    url = f"https://apply.workable.com/api/v1/widget/accounts/{slug}"
    data = safe_get_json(url) or {}
    out = []
    for j in data.get("jobs", []):
        jid = j.get("shortcode") or j.get("id")
        title = j.get("title")
        loc = ", ".join(filter(None, [j.get("city"), j.get("state"), j.get("country")]))
        apply_url = j.get("url") or f"https://apply.workable.com/{slug}/j/{jid}/"
        if title:
            out.append(make_job(company, pkey, "Workable", jid, title, loc, apply_url))
    return out

def collect_smartrecruiters(emp: dict) -> list[dict]:
    company = emp["Employer"]
    pkey = emp["Portal Key"]
    slug = extract_host_slug(emp["Career URL"]) or pkey.split("/")[-1]
    url = f"https://api.smartrecruiters.com/v1/companies/{slug}/postings"
    data = safe_get_json(url) or {}
    out = []
    for j in data.get("content", []):
        jid = j.get("id")
        title = j.get("name")
        loc = ((j.get("location") or {}).get("fullLocation")) or ""
        apply_url = j.get("applyUrl") or f"https://jobs.smartrecruiters.com/{slug}/{jid}"
        if title:
            out.append(make_job(company, pkey, "SmartRecruiters", jid, title, loc, apply_url))
    return out

def collect_workday(emp: dict) -> list[dict]:
    company = emp["Employer"]
    pkey = emp["Portal Key"]
    career_url = emp["Career URL"]
    parts = [p for p in career_url.replace("https://", "").replace("http://", "").split("/") if p]
    if len(parts) < 2:
        return []
    host = parts[0]
    tenant = host.split(".")[0]
    site = parts[-1].split("?")[0]
    api_url = f"https://{host}/wday/cxs/{tenant}/{site}/jobs"
    out = []
    offset = 0
    limit = 20
    while True:
        payload = {"appliedFacets": {}, "limit": limit, "offset": offset, "searchText": ""}
        data = safe_post_json(api_url, payload) or {}
        postings = data.get("jobPostings") or []
        if not postings:
            break
        for p in postings:
            title = p.get("title") or ""
            ext_path = p.get("externalPath") or ""
            req_id = (p.get("bulletFields") or [ext_path or title])[0]
            loc = p.get("locationsText") or ""
            apply_url = urljoin(f"https://{host}/en-US/{site}", ext_path) if ext_path else career_url
            if title:
                out.append(make_job(company, pkey, "Workday", req_id, title, loc, apply_url))
        offset += limit
        total = data.get("total") or 0
        if offset >= total or offset >= 200:
            break
    return out
