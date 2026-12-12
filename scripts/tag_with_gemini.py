import json
import os
import time
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

MODEL_NAME = "gemini-3.5-flash-lite"


class MaritimeJobTags(BaseModel):
    is_relevant_maritime: bool = Field(
        description=(
            "True if the posting is an actual maritime, vessel, shipyard, port, or merchant mariner job "
            "rather than a generic navigation link, policy page, login, or non-maritime corporate role."
        )
    )
    department: str = Field(
        description="One of: Deck, Engine, Steward/Galley, Operations/Port, Marine/Offshore, Other"
    )
    entry_level_friendly: bool = Field(
        description=(
            "True if suitable for entry-level mariners, OS, Wiper, Steward Utility/Cook helper, "
            "or roles where no prior sea-time or license is required."
        )
    )
    credentials_mentioned: list[str] = Field(
        default_factory=list,
        description=(
            "Relevant credentials mentioned or implied, e.g. MMC, TWIC, STCW, Medical Certificate, "
            "ServSafe, US Citizen."
        ),
    )
    summary: str = Field(
        description="One concise sentence summarizing the role."
    )


def _fallback_tags(job: dict) -> dict:
    return {
        "is_relevant_maritime": True,
        "department": "Other",
        "entry_level_friendly": False,
        "credentials_mentioned": [],
        "summary": (job.get("title") or "").strip(),
    }


def tag_new_jobs(jobs: list[dict], batch_size: int = 15) -> None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key or not jobs:
        return

    client = genai.Client(api_key=api_key)

    for start in range(0, len(jobs), batch_size):
        chunk = jobs[start : start + batch_size]
        prompt_items = [
            {
                "index": i,
                "company": j.get("company", ""),
                "title": j.get("title", ""),
                "location": j.get("location", ""),
                "apply_url": j.get("apply_url", ""),
            }
            for i, j in enumerate(chunk)
        ]

        prompt = (
            "Evaluate these listings for a US merchant mariner & maritime job board.\n"
            "Mark is_relevant_maritime=false for generic site links, login/account links, "
            "privacy/cookie notices, general career landing pages, or non-maritime roles.\n"
            "Return a JSON array with one MaritimeJobTags object per item in the exact same order.\n\n"
            f"Listings:\n{json.dumps(prompt_items, indent=2)}"
        )

        try:
            resp = client.models.generate_content(
                model=MODEL_NAME,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=list[MaritimeJobTags],
                    temperature=0.1,
                ),
            )
            parsed = json.loads(resp.text or "[]")
            for i, job in enumerate(chunk):
                if i < len(parsed) and isinstance(parsed[i], dict):
                    job["tags"] = parsed[i]
                else:
                    job["tags"] = _fallback_tags(job)
        except Exception:
            for job in chunk:
                job["tags"] = _fallback_tags(job)

        time.sleep(0.5)
