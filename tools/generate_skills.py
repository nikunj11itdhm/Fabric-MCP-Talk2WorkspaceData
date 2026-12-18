"""Generate the per-model sections of skills/SKILL.md for every semantic model in the workspace.

Usage:  python -m tools.generate_skills [--force] [--only "Model name"]

For each model it reads the schema through the Fabric MCP server, asks the LLM to write a
description / glossary / rules / example DAX grounded only in that schema, validates the example
DAX by running it, and appends a deterministic schema reference. Existing sections are kept unless --force.
"""
import argparse
import asyncio
import json
import re

from mcp.shared.exceptions import McpError

from app import config
from app.agent import _client
from app.fabric import list_semantic_models, mcp_session
from app.skills import load_all, upsert

PROMPT = """You write skill files that help a chatbot answer business questions from a Power BI semantic model using DAX.
Use ONLY names present in the schema below; never invent tables, columns or measures.
Return a JSON object with these keys:
- "description": 1-2 sentences (max 350 chars) saying which business questions this model answers, naming the main subject areas and typical terms users would say.
- "keywords": array of 6-12 lowercase terms users would use for this model.
- "glossary": array of strings like "revenue -> measure [Sales]" mapping business terms to measures/columns (max 15). Use exact table[column] / [measure] names.
- "rules": array of short, model-specific DAX/usage rules (max 8): which measures to prefer, which date table/columns to filter on, hierarchies, columns to avoid, known quirks visible in the schema.
- "example_dax": ONE valid DAX query with a single EVALUATE statement, using TOPN to keep rows small, that answers a typical question. Quote table names with spaces.

Semantic model name: {name}
Schema JSON:
{schema}
"""


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60]


def one_line(text: str) -> str:
    return " ".join(str(text).split())


async def get_schema(session, model_id: str):
    last = ""
    for _ in range(3):
        try:
            result = await session.call_tool("GetSemanticModelSchema", {"artifactId": model_id})
        except McpError as exc:
            last = str(exc)
            if "on-premises" in last:
                break
            await asyncio.sleep(3)
            continue
        text = "\n".join(c.text for c in result.content if getattr(c, "text", None))
        if not result.isError:
            return json.loads(text)["schema"], ""
        last = text
        if "on-premises" in text:
            break
        await asyncio.sleep(3)
    return None, last


def schema_reference(schema: dict) -> str:
    lines = ["### Schema reference"]
    for table in schema.get("Tables", []):
        cols = [c["Name"] for c in table.get("Columns", [])]
        shown = ", ".join(cols[:30]) + (f", ... (+{len(cols) - 30} more)" if len(cols) > 30 else "")
        lines.append(f"- **{table['Name']}**" + (f" - {table['Description']}" if table.get("Description") else ""))
        if cols:
            lines.append(f"  - Columns: {shown}")
        if table.get("Measures"):
            lines.append("  - Measures: " + ", ".join(f"[{m['Name']}]" for m in table["Measures"]))
    rels = schema.get("ActiveRelationships") or []
    if rels:
        lines.append("\n#### Relationships")
        lines += [f"- `{json.dumps(r, separators=(',', ':'))}`" for r in rels[:40]]
    return "\n".join(lines)


async def ask_llm(client, name: str, schema: dict) -> dict:
    resp = await client.chat.completions.create(
        model=config.AOAI_DEPLOYMENT,
        messages=[{"role": "user", "content": PROMPT.format(name=name, schema=json.dumps(schema)[:60000])}],
        response_format={"type": "json_object"},
    )
    return json.loads(resp.choices[0].message.content)


async def validate_dax(session, model_id: str, dax: str) -> bool:
    try:
        result = await session.call_tool("ExecuteQuery", {"artifactId": model_id, "daxQueries": [dax], "maxRows": 5})
        return not result.isError
    except Exception:
        return False


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--only")
    args = parser.parse_args()

    models = await list_semantic_models(config.FABRIC_WORKSPACE_ID)
    existing = set(load_all())
    client = _client()

    async with mcp_session() as session:
        for model in models:
            name = model["name"]
            if args.only and args.only.lower() != name.lower():
                continue
            if name.lower() in existing and not args.force:
                print(f"skip    {name} (section exists)")
                continue

            schema, error = await get_schema(session, model["id"])
            head = [f"## Model: {name}", f"id: {model['id']}"]

            if schema is None:
                text = "\n".join(
                    head
                    + [
                        f"description: Semantic model '{name}' (not queryable through the MCP server right now).",
                        "keywords: ",
                        "",
                        "This model could not be read via the Fabric MCP server:",
                        "",
                        f"> {one_line(error)[:400]}",
                        "",
                        "Tell the user the model cannot be queried and why instead of guessing.",
                    ]
                )
                upsert(name, text)
                print(f"limited {name}: {one_line(error)[:90]}")
                continue

            info = await ask_llm(client, name, schema)
            dax = (info.get("example_dax") or "").strip()
            dax_ok = bool(dax) and await validate_dax(session, model["id"], dax)

            parts = head + [
                f"description: {one_line(info.get('description', name))}",
                f"keywords: {', '.join(info.get('keywords', []))}",
                "",
                "### Business glossary",
                *[f"- {one_line(g)}" for g in info.get("glossary", [])],
                "",
                "### Rules",
                *[f"- {one_line(r)}" for r in info.get("rules", [])],
            ]
            if dax_ok:
                parts += ["", "### Example DAX (validated)", "```", dax, "```"]
            parts += ["", schema_reference(schema)]
            upsert(name, "\n".join(parts))
            print(f"created {name} (example DAX {'validated' if dax_ok else 'dropped'})")


if __name__ == "__main__":
    asyncio.run(main())
