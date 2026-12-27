# Opportunity Scout

A personal agent that lives on a Fly.io Sprite and helps a student find contests worth entering.

It takes a short profile — role, skills, weekly hours and a hard entry-fee limit — then searches for opportunities through the **Tavily Sprites connector**, scores each result for eligibility, prize, deadline, effort and skill match, explains the ranking, and records the human's approve/skip decision. The agent never publishes, pays or submits anything by itself.

## Why a Sprite?

The Tavily credential stays outside the Sprite. Inside the Sprite, the app runs:

```bash
sprite-env connectors find tavily
```

When the Tavily MCP connector is connected, the app reads `connector.gateway_base_url`, then calls the MCP `tavily_search` tool at `<gateway>/mcp` without an `Authorization` header. The gateway identifies the Sprite and attaches the credential. No API key is stored in this repository or in the Sprite filesystem.

Outside a Sprite, the app clearly falls back to curated sample data so reviewers can still try the interface and scoring logic. On the Sprite, live Tavily results are merged with curated leads, de-duplicated, cached for six hours to protect search credits, and labelled by source and confidence.

Live demo: https://opportunity-scout-caoe7.sprites.app

## What the demo shows

- A student profile with a hard no-entry-fee rule.
- Live Tavily search through a Sprites connector, plus curated contest leads.
- Pursue / Consider / Skip verdicts with reasons, warnings and next-step checklists.
- Persistent approve/skip decisions stored on the Sprite.
- A monthly Sprite spend limit and a six-hour search cache to keep costs bounded.

## Run locally

```bash
python3 app.py
```

Open <http://localhost:8080>.

## Run on a Sprite

1. Create a Sprite and set a low monthly spend limit first.
2. Copy this directory into the Sprite.
3. Connect Tavily in the Fly.io dashboard and grant access only to this Sprite.
4. Start the app on port 8080 and register it as the `http` service.
5. Verify `/health`, then open the Sprite URL and run a scout.

## Safety rules

- No entry fee above the human's stated limit.
- Official rules must be verified before applying.
- The agent prepares checklists; the human approves publishing and submission.
- Search results are leads, not proof of eligibility or prize payment.

## Built for

Fly.io Hack-mas 2026. Project concept and first implementation started on 2026-12-28.
