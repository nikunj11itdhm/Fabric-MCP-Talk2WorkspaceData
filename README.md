# 💬 Talk2WorkspaceData – Fabric MCP Chatbot for Semantic Models

A Copilot-style chat app that answers business questions from the **Power BI / Fabric semantic models** in your
workspace. It uses the **Fabric MCP server** to read model schemas and run DAX, and **Azure OpenAI** (Microsoft Entra ID,
no API keys) to reason over the results. Every answer comes back as a written insight, KPI cards, a chart and a data
table.

> **Natural-language questions · Fabric MCP (schema + DAX) · Azure OpenAI with Entra ID · Insight + KPI cards + chart + table · Per-model skills**

<img src="static/assets/microsoft-fabric.svg" alt="Microsoft Fabric" width="22" align="center"> **Built for Microsoft Fabric** – connects to your Fabric workspace through the Fabric MCP server.

![Welcome screen](docs/screenshots/01-welcome.png)

<p align="center">
  <a href="docs/demo.mp4">
    <img src="docs/demo-preview.gif" alt="Demo: ask a question, get an insight with KPI cards, chart and table" width="760">
  </a>
</p>

▶ **[Play the full demo with voice-over (MP4, ~2 min)](docs/demo.mp4)** – what Fabric MCP is, then question → Fabric MCP → insight, KPI cards, chart and table. The preview above is silent; the MP4 has a narrated voice-over.
  Subtitles: [demo.srt](docs/demo.srt)

---

## 📋 Table of Contents

- [🎯 Overview](#-overview)
- [📐 Architecture](#-architecture)
- [🖼️ Screenshots](#️-screenshots)
- [🚀 Prerequisites](#-prerequisites)
- [📝 Step-by-Step Setup Guide](#-step-by-step-setup-guide)
  - [Step 1: Clone and Install](#step-1-clone-and-install)
  - [Step 2: Create Local Configuration](#step-2-create-local-configuration)
  - [Step 3: Sign In to the Fabric Tenant](#step-3-sign-in-to-the-fabric-tenant)
  - [Step 4: Grant Azure OpenAI Access (No Key)](#step-4-grant-azure-openai-access-no-key)
  - [Step 5: Confirm Fabric Permissions](#step-5-confirm-fabric-permissions)
  - [Step 6: Generate Model Skills](#step-6-generate-model-skills)
  - [Step 7: Run Locally](#step-7-run-locally)
  - [Step 8: Ask Questions](#step-8-ask-questions)
  - [Step 9: Deploy to Azure (Optional)](#step-9-deploy-to-azure-optional)
- [⚙️ Configuration Reference](#️-configuration-reference)
- [🧠 How a Question Is Answered](#-how-a-question-is-answered)
- [🧩 Skills (Per-Model Guidance)](#-skills-per-model-guidance)
- [🔌 API Reference](#-api-reference)
- [🗂️ Repository Structure](#️-repository-structure)
- [🧪 Testing](#-testing)
- [❓ Troubleshooting](#-troubleshooting)
- [🔐 Publishing Without Credentials](#-publishing-without-credentials)
- [🛡️ Security Notes](#️-security-notes)
- [™️ Trademarks](#️-trademarks)
- [🤝 Contributing](#-contributing)

---

## 🎯 Overview

Talk2WorkspaceData lets anyone with access to a Fabric workspace ask questions such as *"Show United States sales by year with
profit margin"* and get a trustworthy answer. The LLM never sees your raw data store; it only calls two read-only MCP
tools (`GetSemanticModelSchema`, `ExecuteQuery`) as the signed-in user, so **row-level security and Build permissions
apply**.

| Component | Purpose |
| --- | --- |
| **Chat UI** (`static/index.html`) | Copilot-style single page: welcome cards, insight, KPI cards, SVG charts, tables, follow-up pills |
| **FastAPI backend** (`app/main.py`) | Serves the UI and the `/api/*` endpoints |
| **Agent loop** (`app/agent.py`) | Azure OpenAI tool-calling loop (max `MAX_TOOL_ROUNDS` rounds) |
| **Fabric MCP client** (`app/fabric.py`) | Authenticated streamable-HTTP session to the Fabric MCP server + Fabric REST model listing |
| **Skills loader** (`app/skills.py`) | Reads `skills/SKILL.md`; routes questions to the right semantic model |
| **Visuals builder** (`app/visuals.py`) | Turns real DAX result rows into KPI cards, a chart spec and a table; suggests follow-ups |
| **Skill generator** (`tools/generate_skills.py`) | Writes one guidance section per semantic model from its live schema |

### Key Capabilities

| Capability | Behavior |
| --- | --- |
| Model routing | Picks the best-matching semantic model from the question using the skills file |
| Grounded DAX | Reads the schema first, prefers existing measures, retries on DAX errors |
| Visual answers | Insight text + up to 4 KPI cards + column / bar / line / donut chart + table |
| No invented numbers | The LLM only chooses the *layout*; every figure is read from the DAX result rows |
| Follow-up suggestions | Three clickable pills that fill the prompt box (edit, then send) |
| Transparency | "Show how I got this" lists every tool call and the DAX that ran |
| Credential model | Microsoft Entra ID everywhere (`az login`, browser, or managed identity) – **no API keys, no secrets** |
| Multi-turn | Keeps the conversation so you can drill down ("now break that down by product") |

---

## 📐 Architecture

```text
┌─────────────┐   POST /api/chat    ┌──────────────────────┐   tool calls    ┌──────────────────────────┐
│  Browser    │ ──────────────────► │  FastAPI + agent     │ ──────────────► │  Fabric MCP server       │
│  chat UI    │ ◄────────────────── │  (app/agent.py)      │ ◄────────────── │  GetSemanticModelSchema  │
│             │  answer + visuals   │                      │   schema / rows │  ExecuteQuery (DAX)      │
└─────────────┘                     │                      │                 └──────────────────────────┘
                                    │                      │   chat + tools  ┌──────────────────────────┐
                                    │                      │ ──────────────► │  Azure OpenAI (Entra ID) │
                                    │                      │                 └──────────────────────────┘
                                    │                      │   list models   ┌──────────────────────────┐
                                    │                      │ ──────────────► │  Fabric REST API         │
                                    └──────────────────────┘                 └──────────────────────────┘
```

All calls to Fabric run **as the signed-in user** (delegated token), so what the bot can see equals what you can see.

---

## 🖼️ Screenshots

| | |
| --- | --- |
| ![Trend answer with KPI cards and line chart](docs/screenshots/02-trend-line-chart.png) | ![Table and follow-up suggestions](docs/screenshots/03-table-and-followups.png) |
| **Insight, KPI cards and line chart** | **Data table and follow-up pills** |
| ![Category share donut chart](docs/screenshots/04-category-share-donut.png) | |
| **Share-of-total as a donut chart** | |

Screenshots use the public AdventureWorks sample model; workspace identifiers are masked.

---

## 🚀 Prerequisites

| Requirement | Details |
| --- | --- |
| **Python** | 3.11 or newer |
| **Azure CLI** | `az --version`; used for `az login` (the default sign-in) |
| **Fabric workspace** | With at least one semantic model, on an **active** Fabric / Power BI capacity |
| **Fabric permissions** | At least **Build** permission on each semantic model you want to query |
| **Fabric tenant setting** | *Users can use the Power BI Model Context Protocol server endpoint* enabled by a Fabric admin |
| **Azure OpenAI** | A chat model deployment (tool calling support) in a resource that uses a custom domain endpoint |
| **Azure OpenAI role** | **Cognitive Services OpenAI User** on that resource for the account you sign in with |

> The Fabric capacity must be running. A paused capacity returns `CapacityNotActive` for every query.

---

## 📝 Step-by-Step Setup Guide

### Step 1: Clone and Install

```powershell
git clone https://github.com/nikunj11itdhm/Fabric-MCP-Talk2WorkspaceData.git
cd Fabric-MCP-Talk2WorkspaceData

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

macOS / Linux: `source .venv/bin/activate` instead of the `Activate.ps1` line.

### Step 2: Create Local Configuration

```powershell
copy .env.example .env
```

Edit `.env` and set at least these values (everything else has a sensible default):

| Variable | What to put |
| --- | --- |
| `FABRIC_WORKSPACE_ID` | The GUID in your workspace URL: `https://app.fabric.microsoft.com/groups/<WORKSPACE_ID>/...` |
| `AZURE_TENANT_ID` | Tenant ID of the account that owns the workspace (recommended) |
| `AZURE_OPENAI_ENDPOINT` | e.g. `https://<resource>.openai.azure.com/` (an endpoint ending in `/openai/v1` also works) |
| `AZURE_OPENAI_DEPLOYMENT` | Your chat deployment name |

`.env` is git-ignored. **Never commit it.**

### Step 3: Sign In to the Fabric Tenant

```powershell
az login --tenant <your-tenant-id>
az account show --query "{user:user.name,tenant:tenantId}" -o json
```

Confirm the account and tenant are the ones that can open the workspace. Prefer a browser pop-up instead? Set
`AUTH_MODE=browser` in `.env`.

### Step 4: Grant Azure OpenAI Access (No Key)

Talk2WorkspaceData authenticates to Azure OpenAI with Microsoft Entra ID, so no API key is needed. Give your signed-in account
the **Cognitive Services OpenAI User** role on the Azure OpenAI resource:

```powershell
az role assignment create `
  --assignee <your-user-object-id-or-upn> `
  --role "Cognitive Services OpenAI User" `
  --scope <azure-openai-resource-id>
```

Role assignments can take a few minutes to propagate.

### Step 5: Confirm Fabric Permissions

1. Open the workspace in the Fabric portal and check your role (Viewer works if you also have **Build** on the models).
2. Ask a Fabric admin to confirm the tenant setting **Users can use the Power BI Model Context Protocol server endpoint**
   is on for you.
3. Confirm the capacity hosting the workspace is **Active** (not paused).

Quick connectivity check:

```powershell
python -c "import asyncio; from app.fabric import mcp_session
async def m():
    async with mcp_session() as s: print([t.name for t in (await s.list_tools()).tools])
asyncio.run(m())"
```

Expected: a list containing `ExecuteQuery` and `GetSemanticModelSchema`.

### Step 6: Generate Model Skills

The repo ships `skills/SKILL.md` with a single example section. Replace it with sections generated from your real models:

```powershell
python -m tools.generate_skills          # creates a section for every model that has none
python -m tools.generate_skills --force  # regenerate all sections
python -m tools.generate_skills --only "My Model"
```

For each model the generator reads the schema over MCP, asks the LLM for a description, glossary and rules, runs the
example DAX to validate it, and writes a `## Model: <name>` section. Models that cannot be queried (for example, on-premises
data sources) get a stub section that says why. Review the file and add your own business terms.

### Step 7: Run Locally

```powershell
python -m uvicorn app.main:app --port 8000
```

Open <http://127.0.0.1:8000>. The sidebar should list your semantic models and show the workspace ID.

### Step 8: Ask Questions

Click a starter card or type a question, for example:

- *Top 5 product categories by sales*
- *Show United States sales by year with profit margin*
- *Sales share by category as a breakdown*

Use **Show how I got this** under any answer to see the tool calls and DAX. Click a follow-up pill to load it into the
prompt box.

### Step 9: Deploy to Azure (Optional)

> This outline has not been verified end to end. Treat it as a starting point.

1. Host the FastAPI app (for example Azure App Service or Container Apps) with start command
   `python -m uvicorn app.main:app --host 0.0.0.0 --port 8000`.
2. Enable a **managed identity** on the host and set the app settings:
   `AUTH_MODE=managed_identity`, `AZURE_OPENAI_AUTH_MODE=managed_identity`, `MANAGED_IDENTITY_CLIENT_ID` (user-assigned only),
   plus the Azure OpenAI and workspace settings from Step 2.
3. Give the identity **Cognitive Services OpenAI User** on the Azure OpenAI resource.
4. Give the identity access to the Fabric workspace and enable the tenant setting that lets service principals call
   Fabric APIs. **Row-level security is not enforced for service principals**, so keep `AUTH_MODE=cli` / `browser`
   (per-user sign-in) if you rely on RLS.
5. Put the app behind authentication; the API has none of its own.

---

## ⚙️ Configuration Reference

| Variable | Default | Purpose |
| --- | --- | --- |
| `FABRIC_WORKSPACE_ID` | – | Workspace whose semantic models are used |
| `FABRIC_MCP_URL` | `https://api.fabric.microsoft.com/v1/mcp/powerbi` | Remote Fabric MCP server (the Fabric IQ MCP endpoint, which exposes the same two tools, also works) |
| `FABRIC_SCOPE` | `https://api.fabric.microsoft.com/.default` | Token scope for Fabric |
| `FABRIC_API_URL` | `https://api.fabric.microsoft.com/v1` | Fabric REST API used to list models |
| `AUTH_MODE` | `cli` | Fabric sign-in: `cli`, `browser`, `default`, `managed_identity` |
| `AZURE_TENANT_ID` | – | Tenant of the account that owns the workspace |
| `AZURE_OPENAI_ENDPOINT` | – | Azure OpenAI endpoint |
| `AZURE_OPENAI_DEPLOYMENT` | – | Chat model deployment name |
| `AZURE_OPENAI_API_VERSION` | `2024-10-21` | API version (ignored for `/openai/v1` endpoints) |
| `AZURE_OPENAI_AUTH_MODE` | `same` | `same` reuses `AUTH_MODE`; `managed_identity` uses the host identity |
| `MANAGED_IDENTITY_CLIENT_ID` | – | Client ID for a user-assigned managed identity |
| `ENABLE_GENERATE_QUERY` | `false` | Let the model use the MCP `GenerateQuery` tool (consumes Copilot capacity) |
| `MAX_TOOL_ROUNDS` | `10` | Maximum tool-calling rounds per question |

---

## 🧠 How a Question Is Answered

1. The browser posts the conversation to `/api/chat`.
2. The agent gives the LLM the model index from `skills/SKILL.md` plus the tools `load_skill`, `list_semantic_models`
   and the MCP tools.
3. The LLM calls **`load_skill`** for the matching model and gets its id, glossary, rules and schema reference.
4. It calls **`GetSemanticModelSchema`**, writes DAX and calls **`ExecuteQuery`** (retrying on errors).
5. The real query rows are captured. A second, small LLM call chooses the **layout** (KPIs, chart type, table columns,
   follow-ups); `app/visuals.py` fills every value from the captured rows.
6. The API returns `{ reply, steps, visuals, suggestions }` and the UI renders them.

Only read-only tools are exposed. The system prompt forbids modifying models and inventing data.

---

## 🧩 Skills (Per-Model Guidance)

All guidance lives in one file, `skills/SKILL.md`, with one section per model:

```markdown
## Model: AdventureWorks Sales
id: <semantic-model-guid>
description: Sales, orders, customers and products. Use for revenue, profit, YoY and top-N questions.
keywords: sales, revenue, profit, orders

### Business glossary
- "revenue" -> measure `[Sales]`
### Rules
- Use the date table for time slicing.
### Example DAX
```

Only each model's name, description and keywords are sent with every request; the full section is loaded on demand
through `load_skill`, so adding many models does not bloat the prompt. Good `description` and `keywords` are what make
routing accurate, so edit them to match how your users speak.

---

## 🔌 API Reference

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/` | Chat UI |
| `GET` | `/api/config` | Workspace ID and MCP URL in use |
| `GET` | `/api/models` | Semantic models in the workspace (`id`, `name`, `description`) |
| `POST` | `/api/chat` | Body: `{ "messages": [{ "role": "user", "content": "..." }], "workspace_id": "optional" }`. Returns `reply`, `steps`, `visuals` (`kpis`, `chart`, `table`) and `suggestions` |

---

## 🗂️ Repository Structure

```text
Fabric-MCP-Talk2WorkspaceData/
├── app/
│   ├── agent.py              # Azure OpenAI tool-calling loop, system prompt, load_skill / list_semantic_models tools
│   ├── config.py             # Environment-based configuration
│   ├── fabric.py             # Credentials, Fabric REST model listing, MCP session
│   ├── main.py               # FastAPI app and /api routes
│   ├── skills.py             # Single-file skills loader (SKILL.md sections)
│   └── visuals.py            # KPI cards / chart / table builder and follow-up suggestions
├── docs/
│   ├── demo.mp4              # ~2 minute narrated product demo (neural voice-over)
│   ├── demo-preview.gif      # Silent auto-playing preview shown in this README
│   ├── demo.srt              # Subtitles for the demo
│   └── screenshots/          # README images
├── skills/
│   └── SKILL.md              # Per-model guidance (starter template; regenerate for your workspace)
├── static/
│   ├── assets/
│   │   └── microsoft-fabric.svg  # Official Microsoft Fabric icon (see Trademarks)
│   └── index.html            # Copilot-style chat UI (vanilla JS, inline SVG charts)
├── tests/
│   ├── test_skills.py        # SKILL.md parsing, routing index, upsert
│   └── test_visuals.py       # Result parsing, KPI / chart / table resolution
├── tools/
│   └── generate_skills.py    # Generates SKILL.md sections from live schemas
├── .env.example              # Configuration template (no secrets)
├── AGENTS.md                 # Notes for coding agents / contributors
├── pytest.ini
├── requirements.txt
└── requirements-dev.txt
```

---

## 🧪 Testing

```powershell
pip install -r requirements-dev.txt
python -m pytest
```

The tests are offline and cover skills parsing and the visuals builder (the part that guarantees visuals only contain
values from query results). Live behavior depends on your Fabric capacity and Azure OpenAI deployment, so verify it with
Step 8.

---

## ❓ Troubleshooting

| Symptom | Likely cause and fix |
| --- | --- |
| Sidebar shows *"workspace not found"* / `404 WorkspaceNotFound` | The signed-in account cannot see that workspace. Run `az login --tenant <tenant>` with the right account and re-check `FABRIC_WORKSPACE_ID` and `AZURE_TENANT_ID` |
| Answers fail with `CapacityNotActive` | The Fabric capacity is paused. Resume it in the Azure / Fabric portal |
| `This Power BI artifact relies on an on-premises data source` | That model cannot be queried by the MCP server. Pick another model |
| `Power BI couldn't process that request right now` | Transient service error. Retry; `tools.generate_skills` already retries three times |
| MCP connection returns `403` / tool list is empty | The Fabric tenant setting for the Power BI MCP endpoint is off, or you lack Build permission on the model |
| `401` / `PermissionDenied` from Azure OpenAI | Missing **Cognitive Services OpenAI User** role (Step 4), or wrong tenant. Wait a few minutes after assigning the role |
| `DeploymentNotFound` | `AZURE_OPENAI_DEPLOYMENT` must be the *deployment name*, not the model name |
| Visuals missing but text answer present | The layout call failed (it retries once). Ask again; the data table still falls back to the raw result |
| The bot asks a clarifying question | Intended: ambiguous questions (for example no time period) get one short question |
| Port 8000 already in use | Start with `--port 8001` |
| Model chosen is wrong | Improve that model's `description` / `keywords` in `skills/SKILL.md` |

---

## 🔐 Publishing Without Credentials

This repository contains **no secrets and no tenant-specific identifiers**:

- Authentication is Microsoft Entra ID only (delegated user token or managed identity); there is no client secret or API key.
- `.env` is git-ignored; `.env.example` contains placeholders only.
- `skills/SKILL.md` is a generic template. The generated version for your workspace contains your model IDs and schemas, so
  **do not commit it to a public repository** unless you are comfortable sharing that metadata.
- Screenshots use sample data with workspace identifiers masked.

---

## 🛡️ Security Notes

- Queries run as the signed-in user, so Fabric **row-level security and Build permissions apply**. Service principals and
  managed identities do **not** get row-level security.
- Only read-only MCP tools are exposed to the LLM (`GetSemanticModelSchema`, `ExecuteQuery`); there is no write path.
- Results are sent to your own Azure OpenAI deployment. Review your organization's data-handling policy before pointing
  the bot at sensitive models.
- The HTTP API has no authentication of its own. Run it locally, or place it behind your identity provider.
- Tool output returned to the browser ("Show how I got this") can include model IDs and schema details.

---

## ™️ Trademarks

Microsoft, Microsoft Fabric, Power BI and Azure are trademarks of the Microsoft group of companies. The Microsoft Fabric
icon in `static/assets/microsoft-fabric.svg` comes from Microsoft's official icon set
([@fabric-msft/svg-icons](https://www.npmjs.com/package/@fabric-msft/svg-icons)) and is used only next to the product name to
show that this app connects to Microsoft Fabric, as permitted for documentation in
[Microsoft's icon terms](https://learn.microsoft.com/fabric/fundamentals/icons). It is not this project's logo. This is an
independent project that is **not affiliated with or endorsed by Microsoft**.

---

## 🤝 Contributing

1. Fork the repo and create a feature branch.
2. `pip install -r requirements-dev.txt` and make your change.
3. Run `python -m pytest`.
4. Keep secrets, workspace IDs and generated `skills/SKILL.md` content out of commits.
5. Open a pull request describing the change and how you verified it.
