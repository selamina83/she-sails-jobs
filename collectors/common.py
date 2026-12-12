import re
import time
from urllib.parse import urlparse
import requests

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
}

def make_job(
    company: str,
    portal_key: str,
    ats: str,
    req_id: str,
    title: str,
    location: str = "",
    apply_url: str = "",
) -> dict:
    clean_req = re.sub(r"\s+", "_", str(req_id or "").strip())[:80] or re.sub(
        r"[^a-zA-Z0-9_-]+", "_", str(title or "").strip().lower()
    )[:60]
    return {
        "company": (company or "").strip(),
        "portal_key": (portal_key or "").strip(),
        "ats": (ats or "").strip(),
        "req_id": clean_req,
        "title": re.sub(r"\s+", " ", str(title or "").strip()),
        "location": re.sub(r"\s+", " ", str(location or "").strip()),
        "apply_url": (apply_url or "").strip(),
    }

def safe_get_json(url: str, timeout: int = 20, retries: int = 2):
    for attempt in range(retries + 1):
        try:
            resp = requests.get(url, headers=HEADERS, timeout=timeout)
            if resp.status_code == 429 and attempt < retries:
                time.sleep(2 ** (attempt + 1))
                continue
            resp.raise_for_status()
            return resp.json()
        except Exception:
            if attempt == retries:
                raise
            time.sleep(1.5)
    return None

def safe_post_json(url: str, payload: dict, timeout: int = 25, retries: int = 2):
    for attempt in range(retries + 1):
        try:
            resp = requests.post(
                url,
                json=payload,
                headers={**HEADERS, "Content-Type": "application/json"},
                timeout=timeout,
            )
            if resp.status_code == 429 and attempt < retries:
                time.sleep(2 ** (attempt + 1))
                continue
            resp.raise_for_status()
            return resp.json()
        except Exception:
            if attempt == retries:
                raise
            time.sleep(1.5)
    return None

def extract_host_slug(url: str) -> str:
    parsed = urlparse(url or "")
    parts = [p for p in parsed.path.split("/") if p]
    return parts[0] if parts else parsed.netloc.split(".")[0]
