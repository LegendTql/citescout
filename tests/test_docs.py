"""The documentation index stays complete, and the documents that bind a future
contributor (the index and CLAUDE.md) hold nothing private."""

import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
DOCS = ROOT / "docs"
DATED = re.compile(r"^\d{4}-\d{2}-\d{2}-.+\.md$")


def test_every_dated_document_is_in_the_index():
    index = (DOCS / "README.md").read_text(encoding="utf-8")
    dated = sorted(
        p
        for p in DOCS.rglob("*.md")
        if DATED.match(p.name) and "citestudy" not in p.parts
    )
    assert len(dated) >= 46
    missing = [str(p.relative_to(DOCS)) for p in dated if p.name not in index]
    assert missing == [], f"add to docs/README.md: {missing}"


def test_every_link_in_the_index_points_at_a_file():
    index = (DOCS / "README.md").read_text(encoding="utf-8")
    links = re.findall(r"\]\(([^)#]+)\)", index)
    assert len(links) > 50
    broken = [x for x in links if not (DOCS / x).resolve().exists()]
    assert broken == []
    # ... and the tests it names as holding a rule in place exist
    named = set(re.findall(r"`(tests/[\w/]+\.py)", index))
    assert len(named) >= 10 and [t for t in named if not (ROOT / t).exists()] == []


def test_binding_documents_hold_nothing_private():
    for path in (ROOT / "CLAUDE.md", DOCS / "README.md"):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", text), (
            path.name
        )  # an address
        assert not re.search(r"(?:/home/|/mnt/)\w", text), path.name  # a local path
        assert not re.search(r"[\w.+-]+@[\w-]+\.\w", text), path.name  # an email
        assert not re.search(r"\b(?:sk|tvly|key)-[A-Za-z0-9]{8,}", text), path.name
        assert "ssh " not in text and "-p 1" not in text, path.name
