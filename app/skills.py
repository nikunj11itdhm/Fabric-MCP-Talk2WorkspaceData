"""Single-file skills: ./skills/SKILL.md holds one `## Model: <name>` section per semantic model.

Each section starts with `id:`, `description:` and `keywords:` lines followed by free-form guidance
(glossary, rules, example DAX, schema reference). Only name/description/keywords go into the system
prompt; the `load_skill` tool returns the full section of the model that matches the question.
"""
import re
from dataclasses import dataclass
from pathlib import Path

SKILLS_DIR = Path(__file__).resolve().parent.parent / "skills"
SKILL_FILE = SKILLS_DIR / "SKILL.md"
SECTION_RE = re.compile(r"^## Model: (.+)$", re.M)

HEADER = """---
name: fabric-semantic-models
description: Routing and query guidance for every semantic model in the connected Fabric workspace.
---

# Fabric semantic models

How to use this file: pick the model whose description/keywords match the question, use its glossary to map
business terms to measures, and follow its rules. Prefer existing measures over summing columns, keep results
small (TOPN / SUMMARIZECOLUMNS), and say which model you used. If a model is marked as not queryable, tell the
user why instead of guessing.
"""


@dataclass
class Section:
    name: str
    id: str
    description: str
    keywords: str
    text: str


def _split() -> tuple[str, dict[str, str]]:
    if not SKILL_FILE.exists():
        return HEADER, {}
    content = SKILL_FILE.read_text(encoding="utf-8")
    matches = list(SECTION_RE.finditer(content))
    if not matches:
        return content if content.strip() else HEADER, {}
    header = content[: matches[0].start()]
    sections = {}
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
        sections[m.group(1).strip()] = content[m.start() : end].rstrip() + "\n"
    return header, sections


def _meta(text: str, key: str) -> str:
    m = re.search(rf"^{key}: (.*)$", text, re.M)
    return m.group(1).strip() if m else ""


def load_all() -> dict[str, Section]:
    _, sections = _split()
    return {
        name.lower(): Section(name, _meta(t, "id"), _meta(t, "description"), _meta(t, "keywords"), t)
        for name, t in sections.items()
    }


def write_all(sections: dict[str, str]) -> None:
    header, _ = _split()
    SKILLS_DIR.mkdir(exist_ok=True)
    body = "\n".join(t.rstrip() + "\n" for t in sections.values())
    SKILL_FILE.write_text(header.rstrip() + "\n\n" + body, encoding="utf-8")


def upsert(name: str, text: str) -> None:
    _, sections = _split()
    sections[name] = text
    write_all(sections)


def index_text() -> str:
    sections = load_all()
    if not sections:
        return "(none)"
    return "\n".join(
        f"- {s.name}: {s.description}" + (f" (keywords: {s.keywords})" if s.keywords else "")
        for s in sections.values()
    )


def get_skill_text(name: str) -> str:
    sections = load_all()
    section = sections.get(name.strip().lower())
    if not section:
        return f"ERROR: unknown model '{name}'. Available: {', '.join(s.name for s in sections.values()) or 'none'}"
    return section.text
