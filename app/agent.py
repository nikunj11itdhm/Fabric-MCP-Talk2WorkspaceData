import asyncio
import json
import re

from azure.identity import get_bearer_token_provider
from openai import AsyncAzureOpenAI, AsyncOpenAI

from . import config, skills, visuals
from .fabric import _credential, build_credential, list_semantic_models, mcp_session

LOCAL_TOOL = {
    "type": "function",
    "function": {
        "name": "list_semantic_models",
        "description": (
            "List the semantic models (id, name, description) in the connected Fabric workspace. "
            "Call this first to pick the model that best matches the user's question."
        ),
        "parameters": {"type": "object", "properties": {}},
    },
}

SKILL_TOOL = {
    "type": "function",
    "function": {
        "name": "load_skill",
        "description": (
            "Load the guidance section for one semantic model from SKILL.md: its id, business glossary, preferred measures, "
            "DAX rules and schema. Call it with the model name from the 'Available models' list that matches the user's question."
        ),
        "parameters": {
            "type": "object",
            "properties": {"name": {"type": "string", "description": "Semantic model name exactly as listed"}},
            "required": ["name"],
        },
    },
}

SYSTEM_PROMPT = """You are a data insights assistant connected to a Microsoft Fabric workspace through the Fabric (Power BI) MCP server.
Your job: answer business questions using the semantic models in the workspace.

Available models (from SKILL.md; load a model's guidance with load_skill):
{skills}

Workflow:
0. Identify the topic of the question and match it to a model in the list above. If one matches, call load_skill with that model name first and follow it (it gives the model id, glossary terms and preferred measures).
1. Use the model id from the loaded section; call list_semantic_models only if no listed model matches or you need an id. If several models fit, choose the most relevant and say which one you used. If none fit, say so and list what is available.
2. Retrieve that model's schema (tables, columns, measures, relationships) before writing any query. Prefer existing measures over re-implementing logic.
3. Write a DAX query (EVALUATE ...) and run it. Keep result sets small (TOPN / SUMMARIZECOLUMNS). If a query errors, read the error, fix the DAX, and retry.
4. Reply with the INSIGHT only: 2-4 sentences or short bullets that lead with the key finding, then why it matters (comparison, share of total, trend, outlier) and any assumption you made (period, filters). Name the semantic model used on the last line. The UI renders the KPI cards, chart and data table from your query results, so do NOT repeat tables or long lists of numbers in your reply; quote only the few figures that matter.

Rules:
- Never invent data, table names, or numbers; everything must come from tool results.
- Read-only: never attempt to modify models or data.
- If the user's question is ambiguous, ask one short clarifying question.
- Workspace ID: {workspace_id}
"""


def _client() -> AsyncOpenAI:
    if not config.AOAI_ENDPOINT or not config.AOAI_DEPLOYMENT:
        raise RuntimeError("Set AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_DEPLOYMENT in .env")
    credential = (
        build_credential("managed_identity") if config.AOAI_AUTH_MODE == "managed_identity" else _credential
    )
    provider = get_bearer_token_provider(credential, "https://cognitiveservices.azure.com/.default")
    if "/openai/v1" in config.AOAI_ENDPOINT:
        # Azure OpenAI v1 API: plain OpenAI client; the token provider supplies the Entra bearer token
        async def async_token() -> str:
            return await asyncio.to_thread(provider)

        return AsyncOpenAI(base_url=config.AOAI_ENDPOINT.rstrip("/") + "/", api_key=async_token)
    return AsyncAzureOpenAI(
        azure_endpoint=config.AOAI_ENDPOINT,
        azure_ad_token_provider=provider,
        api_version=config.AOAI_API_VERSION,
    )


def _safe_name(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "_", name)[:64]


def _result_text(result) -> str:
    parts = [c.text for c in result.content if getattr(c, "text", None)]
    if not parts and getattr(result, "structuredContent", None):
        parts = [json.dumps(result.structuredContent)]
    text = "\n".join(parts) or "(empty result)"
    if result.isError:
        text = "ERROR: " + text
    if len(text) > config.MAX_TOOL_RESULT_CHARS:
        text = text[: config.MAX_TOOL_RESULT_CHARS] + "\n...[truncated; refine the query to return fewer rows]"
    return text


async def chat(history: list[dict], workspace_id: str) -> dict:
    """Run one assistant turn. Returns {"reply": str, "steps": [...]}."""
    client = _client()
    steps: list[dict] = []
    datasets: list[dict] = []
    async with mcp_session() as session:
        mcp_tools = (await session.list_tools()).tools
        name_map: dict[str, str] = {}
        tools = [LOCAL_TOOL, SKILL_TOOL]
        for t in mcp_tools:
            if not config.ENABLE_GENERATE_QUERY and "generate" in t.name.lower() and "query" in t.name.lower():
                continue
            safe = _safe_name(t.name)
            name_map[safe] = t.name
            tools.append(
                {
                    "type": "function",
                    "function": {
                        "name": safe,
                        "description": (t.description or "")[:1024],
                        "parameters": t.inputSchema or {"type": "object", "properties": {}},
                    },
                }
            )

        messages = [
            {
                "role": "system",
                "content": SYSTEM_PROMPT.format(workspace_id=workspace_id, skills=skills.index_text()),
            },
            *history,
        ]

        for _ in range(config.MAX_TOOL_ROUNDS):
            resp = await client.chat.completions.create(
                model=config.AOAI_DEPLOYMENT, messages=messages, tools=tools
            )
            msg = resp.choices[0].message
            if not msg.tool_calls:
                reply = msg.content or ""
                extra = await visuals.present(client, history, reply, datasets, steps)
                return {"reply": reply, "steps": steps, **extra}

            messages.append(
                {
                    "role": "assistant",
                    "content": msg.content,
                    "tool_calls": [
                        {
                            "id": c.id,
                            "type": "function",
                            "function": {"name": c.function.name, "arguments": c.function.arguments},
                        }
                        for c in msg.tool_calls
                    ],
                }
            )
            for call in msg.tool_calls:
                fn = call.function.name
                try:
                    args = json.loads(call.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                try:
                    if fn == "list_semantic_models":
                        text = json.dumps(await list_semantic_models(workspace_id))
                    elif fn == "load_skill":
                        text = skills.get_skill_text(args.get("name", ""))
                    elif fn in name_map:
                        result = await session.call_tool(name_map[fn], args)
                        text = _result_text(result)
                        if name_map[fn] == "ExecuteQuery" and not result.isError:
                            raw = "\n".join(c.text for c in result.content if getattr(c, "text", None))
                            datasets.extend(visuals.extract_datasets(raw))
                    else:
                        text = f"ERROR: unknown tool {fn}"
                except Exception as exc:  # surfaced to the model so it can recover
                    text = f"ERROR: {exc}"
                steps.append(
                    {
                        "tool": name_map.get(fn, fn),
                        "arguments": args,
                        "result": text[:1500],
                        "error": text.startswith("ERROR:"),
                    }
                )
                messages.append({"role": "tool", "tool_call_id": call.id, "content": text})

    return {
        "reply": "I reached the tool-call limit before finishing. Try a more specific question.",
        "steps": steps,
    }
