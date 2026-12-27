#!/usr/bin/env python3
"""Opportunity Scout: a personal agent for finding worthwhile contests.

Runs with the Python standard library only. On a Fly.io Sprite it discovers
the Tavily connector through `sprite-env` and calls the connector gateway
without ever seeing or storing the Tavily credential. Outside a Sprite it
falls back to clearly-labelled sample data so the demo still works.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
STATE_PATH = ROOT / "state.json"
PORT = int(os.environ.get("PORT", "8080"))


@dataclass
class Profile:
    role: str = "vocational college student"
    skills: str = "JavaWeb, Linux, MySQL, Python, web apps"
    max_entry_fee_usd: float = 0.0
    hours_per_week: int = 8
    goal: str = "win a first cash prize without paying to enter"


@dataclass
class Opportunity:
    title: str
    url: str
    prize_usd: float
    deadline: str
    entry_fee_usd: float
    eligibility: str
    effort_hours: float
    skills: str
    source: str
    notes: str = ""


SAMPLES = [
    Opportunity(
        title="Fly.io Hack-mas",
        url="https://fly.io/hackmas/",
        prize_usd=2500,
        deadline="2027-01-02",
        entry_fee_usd=0,
        eligibility="developers everywhere",
        effort_hours=12,
        skills="Linux, web apps, AI agents",
        source="sample",
        notes="Build a personal agent on a Sprite with one connector.",
    ),
    Opportunity(
        title="Cosmo Hacks",
        url="https://cosmohacks.devpost.com/",
        prize_usd=400,
        deadline="2027-01-19",
        entry_fee_usd=0,
        eligibility="college students",
        effort_hours=20,
        skills="web apps, Python, presentation",
        source="sample",
        notes="Student-life project, public GitHub repo and demo video.",
    ),
    Opportunity(
        title="Speed Demon II",
        url="https://speeddemon.dev/2027/",
        prize_usd=700,
        deadline="2027-02-01",
        entry_fee_usd=0,
        eligibility="adults, solo or teams",
        effort_hours=16,
        skills="Python, algorithms, performance",
        source="sample",
        notes="AI agents race to make slow-language programs fast.",
    ),
    Opportunity(
        title="Paid-entry micro bounty",
        url="https://make.fun/",
        prize_usd=17,
        deadline="2026-12-30",
        entry_fee_usd=1.75,
        eligibility="open",
        effort_hours=6,
        skills="Python, algorithms",
        source="sample",
        notes="Small prize pool and an entry fee: a useful negative example.",
    ),
]


def parse_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value[:10])
    except (TypeError, ValueError):
        return None


def score(opportunity: Opportunity, profile: Profile, today: date | None = None) -> dict:
    today = today or datetime.now(timezone.utc).date()
    deadline = parse_date(opportunity.deadline)
    days_left = (deadline - today).days if deadline else -1
    profile_skills = {s.strip().lower() for s in profile.skills.split(",") if s.strip()}
    wanted_skills = {s.strip().lower() for s in opportunity.skills.split(",") if s.strip()}
    overlap = sorted(profile_skills & wanted_skills)

    points = 0
    reasons: list[str] = []
    warnings: list[str] = []

    if opportunity.entry_fee_usd < 0:
        warnings.append("entry fee not verified yet")
    elif opportunity.entry_fee_usd <= profile.max_entry_fee_usd:
        points += 20
        reasons.append("fits the no-pay-to-enter rule")
    else:
        points -= 35
        warnings.append(f"entry fee ${opportunity.entry_fee_usd:g} exceeds your limit")

    if days_left < 0:
        points -= 60
        warnings.append("deadline has passed")
    elif days_left <= 7:
        points += 18
        reasons.append(f"urgent: {days_left} days left")
    elif days_left <= 35:
        points += 14
        reasons.append(f"enough runway: {days_left} days left")
    else:
        points += 6
        reasons.append(f"later deadline: {days_left} days left")

    if opportunity.prize_usd >= 1000:
        points += 25
        reasons.append(f"meaningful top prize (${opportunity.prize_usd:g})")
    elif opportunity.prize_usd >= 300:
        points += 16
        reasons.append(f"worthwhile prize (${opportunity.prize_usd:g})")
    elif opportunity.prize_usd >= 100:
        points += 8
    else:
        points -= 8
        warnings.append("prize is too small for the effort")

    if overlap:
        points += min(20, 7 * len(overlap))
        reasons.append("skill match: " + ", ".join(overlap))
    else:
        warnings.append("no direct skill match yet")

    weekly_capacity = max(profile.hours_per_week, 1)
    if opportunity.effort_hours <= weekly_capacity * 2:
        points += 12
        reasons.append("fits a two-week effort budget")
    elif opportunity.effort_hours <= weekly_capacity * 4:
        points += 5
    else:
        points -= 10
        warnings.append("likely too much work for the available time")

    eligibility = opportunity.eligibility.lower()
    if any(word in eligibility for word in ("student", "developer", "open", "adult", "everywhere")):
        points += 8
        reasons.append("eligibility looks plausible; verify before applying")

    verdict = "Pursue" if points >= 65 else "Consider" if points >= 45 else "Skip"
    return {
        **asdict(opportunity),
        "score": max(0, min(100, points)),
        "verdict": verdict,
        "days_left": days_left,
        "reasons": reasons,
        "warnings": warnings,
        "checklist": [
            "Verify eligibility, deadline and prize on the official page",
            "Confirm there is no entry fee or required purchase",
            "Pick one narrow project idea and a demo story",
            "Build the smallest working version first",
            "Ask the human to approve publishing and final submission",
        ],
    }


def discover_tavily_gateway() -> tuple[str | None, str]:
    """Return the Tavily MCP connector gateway URL, never a credential."""
    configured = os.environ.get("TAVILY_GATEWAY_URL", "").strip()
    if configured:
        return configured.rstrip("/"), "configured gateway"
    sprite_env = shutil.which("sprite-env")
    if not sprite_env:
        return None, "sprite-env not available"
    try:
        result = subprocess.run(
            [sprite_env, "connectors", "find", "tavily"],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
        payload = json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return None, "connector discovery failed"

    candidates = payload.get("candidates") or []
    if payload.get("match") == "connected":
        candidates = [payload, *candidates]
    for candidate in candidates:
        connector = candidate.get("connector") or {}
        if candidate.get("match") != "connected":
            continue
        if connector.get("provider") not in (None, "tavily_mcp"):
            continue
        gateway = connector.get("gateway_base_url")
        if gateway:
            return gateway.rstrip("/"), "Tavily MCP connected via Sprites gateway"
    return None, "Tavily MCP connector is not connected to this Sprite"


def parse_mcp_payload(raw: str) -> dict:
    """Parse a JSON or server-sent-events MCP response."""
    raw = raw.strip()
    if raw.startswith("{"):
        return json.loads(raw)
    for line in raw.splitlines():
        if line.startswith("data:"):
            return json.loads(line[5:].strip())
    raise json.JSONDecodeError("no MCP data", raw, 0)


def live_search(profile: Profile) -> tuple[list[Opportunity], str]:
    gateway, status = discover_tavily_gateway()
    if not gateway:
        return [], status
    query = (
        "January February 2027 online student hackathon cash prize free entry deadline Devpost"
    )
    body = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "tavily_search",
                "arguments": {
                    "query": query,
                    "search_depth": "basic",
                    "max_results": 8,
                },
            },
        }
    ).encode()
    endpoint = gateway if gateway.endswith("/mcp") else f"{gateway}/mcp"
    request = urllib.request.Request(
        endpoint,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            rpc = parse_mcp_payload(response.read().decode("utf-8"))
        result = rpc.get("result") or {}
        payload = result.get("structuredContent") or {}
        if not payload:
            for content in result.get("content", []):
                if content.get("type") == "text":
                    payload = json.loads(content.get("text") or "{}")
                    break
    except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
        return [], f"connector search failed: {type(exc).__name__}"

    found: list[Opportunity] = []
    for item in payload.get("results", []):
        text = f"{item.get('title', '')} {item.get('content', '')}"
        prize_match = re.search(r"\$\s?([0-9][0-9,]*)", text)
        rupee_match = re.search(r"₹\s?([0-9][0-9,]*)", text)
        date_match = re.search(r"20\d{2}-\d{2}-\d{2}", text)
        deadline = date_match.group(0) if date_match else ""
        if not deadline:
            named = re.search(
                r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d{2})",
                text,
            )
            if named:
                months = {name: i for i, name in enumerate(
                    ["January","February","March","April","May","June","July","August","September","October","November","December"], 1)}
                deadline = f"{named.group(3)}-{months[named.group(1)]:02d}-{int(named.group(2)):02d}"
        prize = float(prize_match.group(1).replace(",", "")) if prize_match else 0
        if not prize and rupee_match:
            prize = round(float(rupee_match.group(1).replace(",", "")) / 83)
        found.append(
            Opportunity(
                title=str(item.get("title") or "Untitled opportunity")[:140],
                url=str(item.get("url") or ""),
                prize_usd=prize,
                deadline=deadline,
                entry_fee_usd=0 if "free" in text.lower() else -1,
                eligibility="student; verify on official page" if "student" in text.lower() else "verify on official page",
                effort_hours=16,
                skills=profile.skills,
                source="Tavily via Sprites connector",
                notes=str(item.get("content") or "")[:280],
            )
        )
    return found, status


def load_state() -> dict:
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {"decisions": {}}


def save_state(state: dict) -> None:
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def scout(profile: Profile) -> dict:
    state = load_state()
    cache = state.get("search_cache") or {}
    cache_key = json.dumps(asdict(profile), sort_keys=True)
    cached_at = cache.get("cached_at", 0)
    now = datetime.now(timezone.utc).timestamp()
    if cache.get("key") == cache_key and now - cached_at < 6 * 60 * 60:
        live = [Opportunity(**item) for item in cache.get("opportunities", [])]
        connector_status = "Tavily MCP connected; showing search cached within 6 hours"
    else:
        live, connector_status = live_search(profile)
        if live:
            state["search_cache"] = {
                "key": cache_key,
                "cached_at": now,
                "opportunities": [asdict(item) for item in live],
            }
            save_state(state)
    seen = {item.url for item in live}
    opportunities = [*live, *(item for item in SAMPLES if item.url not in seen)] if live else SAMPLES
    ranked = sorted((score(item, profile) for item in opportunities), key=lambda x: x["score"], reverse=True)
    for item in ranked:
        item["decision"] = state.setdefault("decisions", {}).get(item["url"], "undecided")
    return {
        "profile": asdict(profile),
        "connector_status": connector_status,
        "mode": "live + curated" if live else "sample",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "opportunities": ranked,
    }


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Opportunity Scout</title>
<style>
body{font-family:Inter,system-ui,sans-serif;margin:0;background:#10131a;color:#f4f1e8}
main{max-width:980px;margin:auto;padding:42px 20px}h1{font-size:clamp(38px,7vw,72px);line-height:.95;margin:0}
.lede{color:#c9c2b4;font-size:19px;max-width:720px}.badge{display:inline-block;border:1px solid #f2c14e;color:#f2c14e;border-radius:999px;padding:6px 11px}
form,.card{background:#1a1f2b;border:1px solid #30384a;border-radius:20px;padding:22px;margin:20px 0}
label{display:block;color:#c9c2b4;margin:12px 0 5px}input{width:100%;box-sizing:border-box;padding:12px;border-radius:10px;border:1px solid #46516a;background:#111622;color:white}
button{background:#f2c14e;border:0;border-radius:999px;padding:12px 18px;font-weight:800;cursor:pointer;margin-top:16px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px}.score{font-size:42px;color:#f2c14e;font-weight:900}
a{color:#8fd3ff}.warn{color:#ffb4a2}.small{color:#aeb6c6;font-size:14px}li{margin:5px 0}
</style></head><body><main>
<span class="badge">A personal agent on a Fly.io Sprite</span>
<h1>Opportunity Scout</h1>
<p class="lede">Tell it who you are and what you refuse to pay for. It searches through a Sprites connector, rejects bad fits, ranks what remains, and leaves publishing and submission to the human.</p>
<form id="profile">
<label>Your role</label><input name="role" value="vocational college student">
<label>Skills</label><input name="skills" value="JavaWeb, Linux, MySQL, Python, web apps">
<label>Maximum entry fee (USD)</label><input name="max_entry_fee_usd" type="number" min="0" step="0.01" value="0">
<label>Hours available each week</label><input name="hours_per_week" type="number" min="1" value="8">
<button>Scout opportunities</button>
</form>
<p id="status" class="small"></p><section id="results" class="grid"></section>
<script>
const form=document.querySelector('#profile'),results=document.querySelector('#results'),status=document.querySelector('#status');
const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function run(event){if(event)event.preventDefault();status.textContent='Scouting…';
 const data=Object.fromEntries(new FormData(form));data.max_entry_fee_usd=Number(data.max_entry_fee_usd);data.hours_per_week=Number(data.hours_per_week);
 const response=await fetch('/api/scout',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
 const payload=await response.json();status.textContent=`Mode: ${payload.mode}. Connector: ${payload.connector_status}.`;
 results.innerHTML=payload.opportunities.map(item=>`<article class="card"><div class="score">${item.score}</div>
 <h2>${esc(item.title)}</h2><p><strong>${esc(item.verdict)}</strong> · $${item.prize_usd} · deadline ${esc(item.deadline||'verify')} (${item.days_left} days)</p>
 <p class="small">${esc(item.notes||'')}</p><ul>${item.reasons.map(r=>`<li>${esc(r)}</li>`).join('')}</ul>
 ${item.warnings.map(w=>`<p class="warn">⚠ ${esc(w)}</p>`).join('')}
 <p><a href="${esc(item.url)}" target="_blank" rel="noreferrer">Official/source page</a></p>
 <button onclick="decide('${encodeURIComponent(item.url)}','approved')">Approve</button>
 <button onclick="decide('${encodeURIComponent(item.url)}','skipped')">Skip</button>
 <p class="small">Decision: ${esc(item.decision)}</p></article>`).join('');}
async function decide(url,decision){await fetch('/api/decision',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url:decodeURIComponent(url),decision})});run();}
form.addEventListener('submit',run);run();
</script></main></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def send_json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path == "/health":
            self.send_json({"ok": True, "service": "opportunity-scout"})
        elif path == "/api/scout":
            self.send_json(scout(Profile()))
        elif path == "/":
            body = PAGE.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_json({"error": "not found"}, 404)

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        try:
            payload = self.read_json()
        except json.JSONDecodeError:
            self.send_json({"error": "invalid JSON"}, 400)
            return
        if path == "/api/scout":
            profile = Profile(
                role=str(payload.get("role") or Profile.role),
                skills=str(payload.get("skills") or Profile.skills),
                max_entry_fee_usd=float(payload.get("max_entry_fee_usd") or 0),
                hours_per_week=int(payload.get("hours_per_week") or 8),
                goal=str(payload.get("goal") or Profile.goal),
            )
            self.send_json(scout(profile))
        elif path == "/api/decision":
            state = load_state()
            state.setdefault("decisions", {})[str(payload.get("url", ""))] = str(payload.get("decision", "undecided"))
            save_state(state)
            self.send_json({"ok": True})
        else:
            self.send_json({"error": "not found"}, 404)

    def log_message(self, format: str, *args: object) -> None:
        print(f"{self.address_string()} - {format % args}")


if __name__ == "__main__":
    print(f"Opportunity Scout listening on http://0.0.0.0:{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
