import re
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import requests
from collectors.common import HEADERS, make_job

JOB_LINK_RE = re.compile(
    r"(job|career|position|opening|requisition|crew|seaman|mariner|cook|steward|mate|engineer|deck|apply|vacanc)",
    re.I,
)

def collect_static_page(emp: dict) -> list[dict]:
    company = emp.get("Employer", "")
    pkey = emp.get("Portal Key", "")
    ats = emp.get("ATS", "") or "Static"
    url = (emp.get("Career URL") or emp.get("Website") or "").strip()
    if not url.startswith("http"):
        return []

    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    out = []
    seen = set()
    for a in soup.find_all("a", href=True):
        href = urljoin(url, (a.get("href") or "").strip())
        text = re.sub(r"\s+", " ", a.get_text(" ", strip=True) or "").strip()
        if not href.startswith("http") or href in seen:
            continue
        if len(text) < 4 or len(text) > 140:
            continue
        if JOB_LINK_RE.search(text) or JOB_LINK_RE.search(href):
            seen.add(href)
            out.append(make_job(company, pkey, ats, href, text, "", href))
    return out
