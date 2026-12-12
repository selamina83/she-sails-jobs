import asyncio
import re
from playwright.async_api import async_playwright
from collectors.common import make_job

JOB_LINK_RE = re.compile(
    r"(job|career|position|opening|requisition|crew|seaman|mariner|cook|steward|mate|engineer|deck|apply|vacanc)",
    re.I,
)

def collect_browser_batch(employers: list[dict], max_concurrency: int = 4) -> tuple[list[dict], list[dict]]:
    if not employers:
        return [], []
    return asyncio.run(_run_batch(employers, max_concurrency=max_concurrency))

async def _run_batch(employers: list[dict], max_concurrency: int = 4) -> tuple[list[dict], list[dict]]:
    jobs: list[dict] = []
    errors: list[dict] = []
    sem = asyncio.Semaphore(max_concurrency)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)

        async def _scrape_one(emp: dict):
            company = emp.get("Employer", "")
            pkey = emp.get("Portal Key", "")
            ats = emp.get("ATS", "") or "Browser"
            url = (emp.get("Career URL") or emp.get("Website") or "").strip()
            if not url.startswith("http"):
                return
            async with sem:
                context = await browser.new_context(
                    user_agent=(
                        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                    ),
                    ignore_https_errors=True,
                )
                page = await context.new_page()
                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=25000)
                    await page.wait_for_timeout(2500)
                    anchors = await page.eval_on_selector_all(
                        "a[href]",
                        """els => els.map(e => ({
                            href: e.href || '',
                            text: (e.innerText || e.textContent || '').replace(/\\s+/g, ' ').trim()
                        }))""",
                    )
                    seen_hrefs = set()
                    for a in anchors:
                        href = (a.get("href") or "").strip()
                        text = (a.get("text") or "").strip()
                        if not href.startswith("http") or href in seen_hrefs:
                            continue
                        if len(text) < 4 or len(text) > 140:
                            continue
                        if JOB_LINK_RE.search(text) or JOB_LINK_RE.search(href):
                            seen_hrefs.add(href)
                            jobs.append(make_job(company, pkey, ats, href, text, "", href))
                except Exception as exc:
                    errors.append({
                        "company": company,
                        "portal_key": pkey,
                        "ats": ats,
                        "url": url,
                        "error": str(exc)[:200],
                    })
                finally:
                    await context.close()

        await asyncio.gather(*[_scrape_one(e) for e in employers])
        await browser.close()

    return jobs, errors
