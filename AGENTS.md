# AGENTS.md

Guidance for coding agents and contributors working in this repository.

## What this project is

Fabric MCP Chatbot is a FastAPI chat app. The backend runs an Azure OpenAI tool-calling loop that uses the Fabric (Power BI) MCP
server to read semantic-model schemas and run DAX, then renders a Copilot-style answer (insight, KPI cards, chart, table).

## Layout

- `app/agent.py` – system prompt, tool definitions (`load_skill`, `list_semantic_models`, MCP tools) and the chat loop.
- `app/visuals.py` – builds KPI / chart / table specs **only from real `ExecuteQuery` rows**; the LLM picks layout, never values.
- `app/skills.py` – loads `skills/SKILL.md` (one `## Model: <name>` section per model).
- `app/fabric.py` – credentials (`cli`, `browser`, `default`, `managed_identity`), MCP session, model listing.
- `static/index.html` – single-file UI, no build step, inline SVG charts.
- `tools/generate_skills.py` – regenerates `SKILL.md` sections from live schemas.

## Commands

```powershell
pip install -r requirements-dev.txt
python -m pytest
python -m uvicorn app.main:app --port 8000
```

## Rules

- Never add API keys, client secrets, tokens, tenant IDs, workspace IDs or real model IDs to the repo. Use `.env` (git-ignored).
- Keep authentication on Microsoft Entra ID (no key-based Azure OpenAI auth).
- Keep the LLM tool set read-only; do not add tools that modify models or data.
- Do not let visuals contain numbers that were not in the query results.
- Do not commit a generated `skills/SKILL.md` that contains real model IDs or schemas.
- Add or update tests in `tests/` when changing `app/visuals.py` or `app/skills.py`.
