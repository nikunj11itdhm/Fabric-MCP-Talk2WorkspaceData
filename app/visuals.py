"""Turn real ExecuteQuery results into UI visuals (KPI cards, chart, table) plus follow-up prompts.

The LLM only picks a *layout spec* (which dataset/columns, chart type, formats). Every number shown is
resolved here from the actual query rows, so visuals can never contain invented values.
"""
import json
import re

from . import config

MAX_ROWS = 200
FORMATS = ("currency", "number", "percent", "compact")

PRESENT_PROMPT = """You prepare the visuals and follow-ups for a data chat answer shown in a Microsoft 365 Copilot-style UI.
The datasets below are REAL query results (index, columns, sample rows). Return one JSON object:
{{
 "kpis": [{{"label": str, "dataset": int, "column": str, "agg": "first|sum|max|min|avg|count", "row": int (optional, with agg "first"), "format": "currency:$|number|percent|compact"}}],
 "chart": {{"type": "column|bar|line|pie|none", "title": str, "dataset": int, "x": str, "y": [str], "sort": "desc|asc|x_asc|none", "limit": int, "format": "..."}},
 "table": {{"title": str, "dataset": int, "columns": [str], "formats": {{"<column>": "currency:$|number|percent|compact|text"}}, "limit": int}} or null,
 "suggestions": [str, str, str]
}}
Rules:
- kpis: 0-4 headline numbers that support the answer (total, top item value, share of total, growth). Use agg "sum" for totals, "first" with row for a specific row.
- chart: only when a dataset has >=2 rows, one categorical or time column for x and numeric y columns with the same unit. "line" for time series (year/month/date), "bar" for ranked categories (horizontal), "column" for few categories, "pie" only for <=6 parts of one whole. Otherwise type "none".
- table: include the most useful dataset (columns in a readable order, max 8 columns, limit <= 20) when it has >=2 columns or >=2 rows; otherwise null.
- formats: "percent" for ratios between 0 and 1 (or columns named like %, margin, share, rate); currency symbol after "currency:" (use the symbol implied by column names/model, default "$"); "text" for identifiers/labels.
- Use column names EXACTLY as they appear in the datasets. No datasets -> kpis [], chart type "none", table null.
- suggestions: 3 short follow-up questions (<90 chars) the user would likely ask next, building on the answer (drill down, compare, trend, related breakdown); do not repeat earlier questions; if the assistant asked a clarifying question, make them possible answers.

Model guidance (may be empty):
{guidance}

Conversation:
{conversation}

Datasets:
{datasets}
"""


def extract_datasets(raw_text: str) -> list[dict]:
    """Parse an ExecuteQuery tool result into datasets: [{"columns": [...], "rows": [[...]]}]."""
    try:
        payload, _ = json.JSONDecoder().raw_decode(raw_text.lstrip())
        tables = payload["executionResult"]["tables"]
    except (ValueError, KeyError, TypeError):
        return []
    out = []
    for t in tables:
        cols = [c.get("name", "") for c in t.get("columns", [])]
        rows = t.get("rows", [])
        if cols and rows:
            out.append({"columns": cols, "rows": rows[:MAX_ROWS]})
    return out


def _norm(name: str) -> str:
    return re.sub(r"[\[\]'\s_]", "", str(name)).lower()


def _col(ds: dict, wanted) -> int | None:
    if wanted is None:
        return None
    cols = ds["columns"]
    for i, c in enumerate(cols):
        if c == wanted:
            return i
    for i, c in enumerate(cols):
        if _norm(c) == _norm(wanted):
            return i
    for i, c in enumerate(cols):  # "Table[Column]" style
        if _norm(c).endswith(_norm(wanted)) or _norm(wanted).endswith(_norm(c)):
            return i
    return None


def _ds(datasets: list[dict], idx):
    try:
        return datasets[int(idx)]
    except (TypeError, ValueError, IndexError):
        return datasets[-1] if datasets else None


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _fmt(f) -> str:
    f = str(f or "number")
    return f if f.split(":")[0] in FORMATS + ("text",) else "number"


def _label(v) -> str:
    return "(blank)" if v is None or v == "" else str(v)


def _resolve_kpis(specs, datasets) -> list[dict]:
    kpis = []
    for s in (specs or [])[:4]:
        ds = _ds(datasets, s.get("dataset"))
        i = _col(ds, s.get("column")) if ds else None
        if i is None:
            continue
        vals = [r[i] for r in ds["rows"] if i < len(r) and _num(r[i])]
        if not vals:
            continue
        agg = s.get("agg", "first")
        if agg == "sum":
            value = sum(vals)
        elif agg == "max":
            value = max(vals)
        elif agg == "min":
            value = min(vals)
        elif agg == "avg":
            value = sum(vals) / len(vals)
        elif agg == "count":
            value = len(vals)
        else:
            row = s.get("row", 0)
            row = row if isinstance(row, int) and 0 <= row < len(ds["rows"]) else 0
            cell = ds["rows"][row][i]
            if not _num(cell):
                continue
            value = cell
        kpis.append({"label": str(s.get("label", ds["columns"][i])), "value": value, "format": _fmt(s.get("format"))})
    return kpis


def _resolve_chart(spec, datasets):
    if not spec or spec.get("type") in (None, "none"):
        return None
    ds = _ds(datasets, spec.get("dataset"))
    if not ds:
        return None
    xi = _col(ds, spec.get("x"))
    ys = [_col(ds, y) for y in (spec.get("y") or [])]
    ys = [y for y in ys if y is not None and any(_num(r[y]) for r in ds["rows"] if y < len(r))]
    if xi is None or not ys or len(ds["rows"]) < 2:
        return None
    ctype = spec.get("type") if spec.get("type") in ("column", "bar", "line", "pie") else "column"
    rows = [r for r in ds["rows"] if xi < len(r)]
    sort = spec.get("sort") or ("x_asc" if ctype == "line" else "desc")
    if sort in ("desc", "asc"):
        rows.sort(key=lambda r: r[ys[0]] if _num(r[ys[0]]) else float("-inf"), reverse=sort == "desc")
    elif sort == "x_asc":
        rows.sort(key=lambda r: (r[xi] is None, str(r[xi]) if not _num(r[xi]) else "", r[xi] if _num(r[xi]) else 0))
    limit = spec.get("limit")
    rows = rows[: limit if isinstance(limit, int) and limit > 0 else 15]
    return {
        "type": ctype,
        "title": str(spec.get("title", "")),
        "format": _fmt(spec.get("format")),
        "labels": [_label(r[xi]) for r in rows],
        "series": [
            {"name": ds["columns"][y], "values": [r[y] if _num(r[y]) else None for r in rows]} for y in ys[:4]
        ],
    }


def _resolve_table(spec, datasets):
    if not spec:
        return None
    ds = _ds(datasets, spec.get("dataset"))
    if not ds:
        return None
    wanted = spec.get("columns") or ds["columns"]
    idxs = [i for i in (_col(ds, c) for c in wanted) if i is not None]
    idxs = list(dict.fromkeys(idxs))[:8] or list(range(min(len(ds["columns"]), 8)))
    formats = spec.get("formats") or {}
    cols = []
    for i in idxs:
        name = ds["columns"][i]
        f = next((v for k, v in formats.items() if _col(ds, k) == i), None)
        if re.search(r"year|\bid\b|key|code|postal|quarter|month", name, re.I):
            f = "text"
        cols.append({"name": name, "format": _fmt(f) if f else "text"})
    limit = spec.get("limit")
    limit = limit if isinstance(limit, int) and limit > 0 else 20
    rows = [[r[i] if i < len(r) else None for i in idxs] for r in ds["rows"][: min(limit, 50)]]
    return {"title": str(spec.get("title", "")), "columns": cols, "rows": rows}


def fallback_table(datasets: list[dict]):
    if not datasets:
        return None
    ds = datasets[-1]
    cols = [{"name": c, "format": "number" if any(_num(r[i]) for r in ds["rows"] if i < len(r)) else "text"}
            for i, c in enumerate(ds["columns"][:8])]
    return {"title": "", "columns": cols, "rows": [r[:8] for r in ds["rows"][:20]]}


async def present(client, history: list[dict], reply: str, datasets: list[dict], steps: list[dict]) -> dict:
    """Return {"visuals": {...}, "suggestions": [...]}. Best-effort: never fails the answer."""
    guidance = next((s["result"] for s in steps if s["tool"] == "load_skill" and not s["error"]), "")
    turns = [*history[-6:], {"role": "assistant", "content": reply}]
    conversation = "\n".join(f"{t['role']}: {t['content'][:1200]}" for t in turns)
    shown = datasets[-3:]
    offset = len(datasets) - len(shown)
    preview = "\n".join(
        f"[{offset + i}] columns={json.dumps(d['columns'])} rows={len(d['rows'])} sample={json.dumps(d['rows'][:12])}"
        for i, d in enumerate(shown)
    ) or "(none)"
    spec = None
    for _ in range(2):
        try:
            resp = await client.chat.completions.create(
                model=config.AOAI_DEPLOYMENT,
                messages=[
                    {
                        "role": "user",
                        "content": PRESENT_PROMPT.format(guidance=guidance, conversation=conversation, datasets=preview),
                    }
                ],
                response_format={"type": "json_object"},
            )
            spec = json.loads(resp.choices[0].message.content)
            break
        except Exception:
            continue
    if spec is None:
        return {"visuals": {"kpis": [], "chart": None, "table": fallback_table(datasets)}, "suggestions": []}

    table = _resolve_table(spec.get("table"), datasets) if spec.get("table") else None
    suggestions = [s.strip() for s in spec.get("suggestions", []) if isinstance(s, str) and s.strip()][:3]
    return {
        "visuals": {
            "kpis": _resolve_kpis(spec.get("kpis"), datasets),
            "chart": _resolve_chart(spec.get("chart"), datasets),
            "table": table,
        },
        "suggestions": suggestions,
    }
