from app import skills

SAMPLE = """---
name: fabric-semantic-models
---

# Header

## Model: Sales Model
id: 11111111-1111-1111-1111-111111111111
description: Sales and revenue questions.
keywords: sales, revenue

### Rules
- Prefer measures.

## Model: HR Model
id: 22222222-2222-2222-2222-222222222222
description: Headcount and hiring.
keywords: headcount, hires
"""


def _use_file(monkeypatch, tmp_path):
    path = tmp_path / "SKILL.md"
    path.write_text(SAMPLE, encoding="utf-8")
    monkeypatch.setattr(skills, "SKILLS_DIR", tmp_path)
    monkeypatch.setattr(skills, "SKILL_FILE", path)
    return path


def test_sections_are_parsed_with_metadata(monkeypatch, tmp_path):
    _use_file(monkeypatch, tmp_path)
    sections = skills.load_all()
    assert set(sections) == {"sales model", "hr model"}
    assert sections["sales model"].id == "11111111-1111-1111-1111-111111111111"
    assert sections["hr model"].keywords == "headcount, hires"


def test_index_lists_every_model_without_bodies(monkeypatch, tmp_path):
    _use_file(monkeypatch, tmp_path)
    index = skills.index_text()
    assert "Sales Model: Sales and revenue questions." in index
    assert "HR Model" in index
    assert "Prefer measures" not in index


def test_get_skill_text_is_case_insensitive_and_reports_unknown(monkeypatch, tmp_path):
    _use_file(monkeypatch, tmp_path)
    assert "Prefer measures." in skills.get_skill_text("sales model")
    assert skills.get_skill_text("Nope").startswith("ERROR: unknown model")


def test_upsert_replaces_a_section_and_keeps_the_others(monkeypatch, tmp_path):
    path = _use_file(monkeypatch, tmp_path)
    skills.upsert("Sales Model", "## Model: Sales Model\nid: 3\ndescription: Updated.\nkeywords: x\n")
    sections = skills.load_all()
    assert sections["sales model"].description == "Updated."
    assert "hr model" in sections
    assert path.read_text(encoding="utf-8").startswith("---\nname: fabric-semantic-models")
