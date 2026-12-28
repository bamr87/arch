"""The public site of a repository, and what it is made from: its documents, the graph, the brief and the changes."""

import json
import re
import textwrap
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest
from conftest import REPO

from archstudio.brief import text
from archstudio.changes import changes, report
from archstudio.extract.common import SourceTree
from archstudio.generate.site import Setting, site
from archstudio.graph import build, export
from archstudio.model import Decision, Element, Model, Operation, Relation
from archstudio.publish import brief_of, look_up, portfolio, publish, subject
from archstudio.repository import designs_in, read_repository
from archstudio.store import dumps, loads

KEY = "ghp_" + "a1B2" * 9
FILES = {
    "README.md": "# Order shop\n\nSells things.\n\n![Shelf](docs/shelf.svg)\n\n[Guide](docs/guide.md) and [a script](javascript:alert(1)).\n\n<script>alert(1)</script><b onclick='alert(1)'>Bold</b>\n",
    "LICENSE": "MIT License\n\nPermission is hereby granted, free of charge",
    "CHANGELOG.md": "# Changes\n\n## 1.0\n",
    "docs/guide.md": "---\ntitle: Refund guide\ntags: [money]\n---\n# Refunds\n\nHow a refund works in the `src/api` folder.\n\n## Steps\n\n[Up](#steps), [home](../README.md) and [code](../src/api/main.py).\n",
    "docs/shelf.svg": "<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>",
    "docs/inside.md": "---\naudience: internal\n---\n# Only for us\n",
    "docs/hidden.md": "# Hidden by a list\n",
    "docs/leak.md": f"# Setup\n\nThe token is {KEY}.\n",
    ".siteignore": "docs/hidden.md\n",
    "src/api/main.py": "x = 1\n",
    "features/features.yml": "schema: features/v1\nfeatures:\n  - id: F1\n    title: Refunds\n    description: Money back.\n    status: shipped\n    paths: [src/api]\n",
}


@pytest.fixture
def repo(tmp_path: Path, shop: Model) -> Path:
    root = tmp_path / "shop"
    next(e for e in shop.elements if e.id == "api").source = "src/api"
    shop.accepted = {"some-rule:api": "The door code is 4711."}
    for path, content in {**FILES, "docs/shop.arch.yml": dumps(shop)}.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(content)
    return root


def make(repo: Path, before: Path | None = None, **setting) -> dict[str, str]:
    s = subject(SourceTree(root=repo), slug="acme/shop")
    return {k: v if isinstance(v, str) else "" for k, v in publish(s, Setting(**setting), before).items()}


class Tags(HTMLParser):
    def __init__(self, page: str):
        super().__init__()
        self.tags: list[tuple[str, dict]] = []
        self.feed(page)
        self.ids = [a["id"] for _, a in self.tags if a.get("id")]

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def broken(files: dict[str, str]) -> list[str]:
    """Links that lead nowhere, anchors that are not there, and ids that are there twice."""
    pages = {p: Tags(c) for p, c in files.items() if p.endswith(".html")}
    out = []
    for path, page in pages.items():
        out += [f"{path}: {x} twice" for x in set(page.ids) if page.ids.count(x) > 1]
        if path == "404.html":
            continue
        for _, attrs in page.tags:
            for link in filter(None, (attrs.get("href"), attrs.get("src"))):
                url = urlsplit(link)
                if url.scheme or url.netloc:
                    continue
                target = (Path("/r") / path).parent / unquote(url.path) if url.path else Path("/r") / path
                name = str(Path(__import__("os").path.normpath(target)).relative_to("/r"))
                if name not in files or (url.fragment and unquote(url.fragment) not in pages[name].ids):
                    out.append(f"{path}: {link}")
    return out


# ---- the repository


def test_documents_are_found_and_what_is_not_public_stays_out(repo):
    r = read_repository(SourceTree(root=repo), slug="acme/shop")
    assert {d.path for d in r.documents} >= {"README.md", "docs/guide.md", "CHANGELOG.md"}
    assert not {d.path for d in r.documents} & {"docs/inside.md", "docs/hidden.md", "docs/leak.md"}
    assert any("docs/leak.md" in w and "GitHub token" in w for w in r.warnings) and KEY not in str(r.warnings)
    guide = next(d for d in r.documents if d.path == "docs/guide.md")
    assert (guide.title, guide.tags) == ("Refund guide", ["money"]) and "README.md" in guide.links
    assert r.license == "MIT" and r.features[0].title == "Refunds"


@pytest.mark.parametrize(
    ("rules", "path", "read"),
    [
        ("notes.md", "docs/notes.md", False),
        ("/notes.md", "docs/notes.md", True),
        ("docs/", "docs/notes.md", False),
        ("docs/*\n!docs/notes.md", "docs/notes.md", True),
        ("**/deep/**", "docs/deep/a.md", False),
        ("docs/*.md", "docs/deep/a.md", True),
        ("a[0-9].md\n# a comment\n", "docs/a7.md", False),
        ("notes.md/", "docs/notes.md", True),
    ],
)
def test_what_git_ignores_is_not_read(tmp_path, rules, path, read):
    (tmp_path / path).parent.mkdir(parents=True)
    (tmp_path / path).write_text("# Notes\n")
    (tmp_path / ".gitignore").write_text(rules)
    assert (path in SourceTree(root=tmp_path).paths()) == read


def test_a_nested_ignore_file_decides_over_the_one_above(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / ".gitignore").write_text("*.md\n")
    (tmp_path / "docs" / ".gitignore").write_text("!kept.md\n")
    for name in ("a.md", "docs/a.md", "docs/kept.md"):
        (tmp_path / name).write_text("# A\n")
    assert SourceTree(root=tmp_path).glob("*.md") == ["docs/kept.md"]


def test_a_repository_says_what_is_no_part_of_its_design(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / ".gitignore").write_text("*.log")  # without a line end
    (tmp_path / ".archignore").write_text("docs/theirs.md\n")
    for name in ("a.log", "docs/theirs.md", "docs/ours.md"):
        (tmp_path / name).write_text("# A\n")
    assert SourceTree(root=tmp_path).paths() == [".archignore", ".gitignore", "docs/ours.md"]


def test_a_link_to_a_design_is_not_a_second_design(tmp_path, shop):
    root = tmp_path / "shop"
    (root / "designs").mkdir(parents=True)
    (root / "designs" / "shop.arch.yml").write_text(dumps(shop))
    (root / "catalog").mkdir()
    (root / "catalog" / "shop.arch.yml").symlink_to("../designs/shop.arch.yml")
    tree = SourceTree(root=root)
    assert designs_in(tree) == ["designs/shop.arch.yml"]
    assert subject(tree, compare=False).model == shop


# ---- the graph, and looking something up


def test_the_graph_ties_documents_features_decisions_and_parts(shop, repo):
    r = read_repository(SourceTree(root=repo))
    g = build(loads((repo / "docs/shop.arch.yml").read_text()), r)
    ties = {(x.source, x.target) for x in g.links}
    ids = {n.id for n in g.nodes}
    assert {"part:api", "data:orders", "doc:docs/guide.md", "doc:README.md"} <= ids
    assert {("doc:README.md", "doc:docs/guide.md"), ("doc:docs/guide.md", "part:api")} <= ties
    assert all(a in ids and b in ids for a, b in ties)
    data = json.loads(export(g, r))
    assert len(data["nodes"]) == len(ids) and len(data["edges"]) == len(data["edge_kinds"]) == len(g.links)
    assert export(g, r) == export(build(loads((repo / "docs/shop.arch.yml").read_text()), r), r)


def test_a_question_finds_the_document_that_answers_it(repo):
    s = subject(SourceTree(root=repo))
    best = look_up(s.model, s.repository, "how does a refund work")[0]
    assert best.id == "doc:docs/guide.md" and "How a refund works" in best.text and best.ties
    assert look_up(s.model, s.repository, "data:orders")[0].id == "data:orders"
    assert not look_up(s.model, s.repository, "zebra")


# ---- change control


def test_what_breaks_others_asks_for_a_decision(shop):
    after = shop.model_copy(deep=True)
    gone = after.operations.pop(0)
    found = changes(shop, after)
    assert [c.weight for c in found.changes] == ["breaks"] and found.unexplained == [
        f"operation:{gone.element}:{gone.method}:{gone.path}"
    ]
    after.decisions.append(
        Decision(id="fewer", title="Offer less", status="proposed", context="c", decision="d", elements=[gone.element])
    )
    found = changes(shop, after)
    assert not found.unexplained and "fewer" in str(found.changes)
    assert "Offer less" in report(found)


def test_a_report_folds_what_repeats_and_puts_decisions_before_details(shop):
    after = shop.model_copy(deep=True)
    for e in after.elements:
        e.properties["checked"] = True
    after.decisions.append(Decision(id="why", title="Check everything", context="c", decision="d"))
    said = report(changes(shop, after))
    assert f"- {len(after.elements)} parts: new properties, such as" in said
    assert said.index("### Decisions") < said.index("### Details")


def test_describing_more_is_not_a_structural_change(shop):
    before = shop.model_copy(deep=True)
    before.elements[1].description = before.elements[1].technology = ""
    assert {c.weight for c in changes(before, shop).changes} == {"detail"}
    assert not changes(shop, shop).changes


def test_a_new_service_and_a_more_open_zone_are_structure(shop):
    after = shop.model_copy(deep=True)
    after.elements.append(Element(id="mail", kind="container", type="service", name="Mail", parent="shop"))
    next(e for e in after.elements if e.id == "db").zone = "public"
    after.relations.append(Relation.model_validate({"from": "api", "to": "mail", "kind": "calls"}))
    after.operations.append(Operation(element="api", method="GET", path="/new"))
    found = {f"{c.what}:{c.id}": c for c in changes(shop, after).changes}
    assert found["element:mail"].weight == "structure" and found["element:mail"].decide
    assert found["element:db"].decide and not found["operation:api:GET:/new"].decide


# ---- the brief


def test_the_brief_has_four_sides(repo):
    said = text(brief_of(subject(SourceTree(root=repo))))
    assert "Shop API" in said and "Refunds" in said and "docs/guide.md" in said and "Refund guide" in said
    assert re.findall(r"^## (\w+)", said, re.M) == ["Technical", "Functional", "Contextual", "Governance"]


# ---- the site


def test_every_link_of_a_site_leads_somewhere(repo):
    files = make(repo, url="https://acme.github.io/shop/")
    assert broken(files) == []
    assert {"index.html", "documents/index.html", "graph.html", "governance.html", "agents.html", "map.html"} <= set(
        files
    )
    index = json.loads(files["api/v1/index.json"])
    assert index["schema_version"] and index["counts"]["documents"] == 3
    for page in re.findall(r"<loc>(.+?)</loc>", files["sitemap.xml"]):
        assert page.removeprefix("https://acme.github.io/shop/").split("#")[0] in {"", *files}


def test_a_site_works_in_a_folder_of_another(repo):
    pages = {k: v for k, v in make(repo).items() if k.endswith(".html") and k != "404.html"}
    for path, page in pages.items():
        for _, attrs in Tags(page).tags:
            for link in filter(None, (attrs.get("href"), attrs.get("src"))):
                assert not link.startswith("/"), f"{path}: {link}"


def test_nothing_of_a_document_runs(repo):
    files = make(repo)
    for path, page in files.items():
        if path.endswith(".html"):
            assert "alert(1)" not in page.replace("javascript:alert(1)", ""), path
            for tag, attrs in Tags(page).tags:
                assert not any(k.startswith("on") for k in attrs), f"{path}: {tag}"
                assert not str(attrs.get("href", "")).startswith("javascript:"), path
                assert tag != "script" or attrs.get("src") or attrs.get("type", "").endswith("json"), path
    assert "documents/README.html" in files and "<b>Bold</b>" in files["documents/README.html"]


def test_a_document_cannot_swallow_the_page_or_take_the_place_of_another(repo):
    (repo / "index.md").write_text(
        "# Home\n\nThe <title> of it, a <textarea>, games/<slug>/ from <template> and `code`.\n\n## After it\n\n- [x] one\n- [ ] two\n\n| | b |\n|-|-|\n| 1 | 2 |\n\n```\nlong\n```\n"
    )
    files = make(repo)
    page = files["documents/index.md.html"]
    assert (
        '<h2 id="after-it">' in page
        and "&lt;textarea&gt;" in page
        and "<h1>Documents</h1>" in files["documents/index.html"]
    )
    assert 'aria-label="Done"' in page and 'aria-label="Not done"' in page
    assert '<pre tabindex="0">' in page and "<th></th>" not in page
    assert broken(files) == []


def test_links_and_headings_of_a_document_fit_the_site(repo):
    (repo / "docs/more.md").write_text(
        "# More\n\n#### 🛠️ Deep\n\n[in](#%EF%B8%8F-deep) [out](../../other/x.md) [mail](mailto:a@b.test) [web](https://b.test/#x)\n"
    )
    page = make(repo)["documents/docs/more.html"]
    assert '<h2 id="-deep">' in page and 'href="#-deep"' in page
    assert "other/x.md" not in page and 'href="mailto:a@b.test"' in page and 'href="https://b.test/#x"' in page


def test_a_public_site_keeps_what_is_not_for_everybody(repo):
    """Weaknesses, reasons they were accepted, settings and internal documents never leave the repository."""
    s = subject(SourceTree(root=repo))
    api = next(e for e in s.model.elements if e.id == "api")
    api.env = {"PRIVATE_HOST": "10.9.8.7"}
    s.model.relations[1].encrypted = s.model.relations[1].authenticated = False
    setting = Setting()
    files = publish(s, setting)
    everything = "\n".join(x if isinstance(x, str) else x.decode("latin-1") for x in files.values())
    for x in (
        "4711",
        "PRIVATE_HOST",
        "10.9.8.7",
        KEY,
        "Only for us",
        "Hidden by a list",
        "unencrypted",
        "not encrypted",
    ):
        assert x not in everything, x
    assert loads(str(files["api/v1/model.json"])).elements
    assert setting.left_out


def test_a_site_remembers_what_changed_since_the_last_one(repo, tmp_path):
    first = make(repo, date="2026-01-01")
    old = tmp_path / "old"
    for path, content in first.items():
        (old / path).parent.mkdir(parents=True, exist_ok=True)
        (old / path).write_text(content)
    path = repo / "docs/shop.arch.yml"
    model = loads(path.read_text())
    model.operations.pop(0)
    path.write_text(dumps(model))
    second = make(repo, before=old, date="2026-02-02", commit="abc1234def")
    log = json.loads(second["api/v1/changes.json"])["published"]
    assert log[0]["date"] == "2026-02-02" and "2026-02-02" in second["governance.html"]
    assert broken(second) == []


def test_the_same_repository_gives_the_same_site(repo):
    assert make(repo) == make(repo)


def test_a_repository_without_a_design_or_documents_still_has_a_site(tmp_path):
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "compose.yml").write_text("services: {api: {image: x}}")
    files = make(tmp_path / "x")
    assert broken(files) == [] and "ead from the code" in files["architecture.html"]


def test_documents_can_stay_on_github(repo):
    files = make(repo, documents="links")
    assert "documents/index.html" in files and "documents/README.html" not in files
    assert "https://github.com/acme/shop/blob/HEAD/docs/guide.md" in files["documents/index.html"]
    assert broken(files) == []


def test_a_site_uses_the_colours_of_the_studio():
    def colours(css: str) -> dict[str, str]:
        return dict(re.findall(r"(--fleet-color-[\w-]+):\s*(#[0-9a-f]+)", css))

    studio = (REPO / "frontend/src/theme.css").read_text()
    site = (REPO / "backend/src/archstudio/generate/web/site.css").read_text()
    for part in (0, 1):
        ours = colours(site.split("data-theme='dark'")[part].split("@media")[0])
        theirs = colours(studio.split("data-theme='dark'")[part].split("@media")[0])
        assert ours and ours.items() <= theirs.items()


# ---- the sites of a landscape


def test_a_portfolio_holds_a_site_for_every_system_with_a_design(repo, tmp_path, shop):
    other = tmp_path / "secret"
    other.mkdir()
    (other / "README.md").write_text("# Nobody may see this\n")
    names = [("shop", "shop"), ("till", "till"), ("secret", None)]
    landscape = Model(
        name="Estate",
        elements=[Element(id=i, kind="system", type="system", name=i.title(), design=d) for i, d in names],
        relations=[Relation.model_validate({"from": "shop", "to": "till", "kind": "calls"})],
    )
    folders = {"shop": repo, "secret": other}
    files, warnings = portfolio(landscape, {"shop": shop, "till": shop}, folders, Setting(url="https://acme.test"))
    pages = {k: v if isinstance(v, str) else "" for k, v in files.items()}
    assert broken(pages) == []
    assert {"index.html", "systems.html", "shop/index.html", "till/index.html"} <= set(pages)
    assert not any(k.startswith("secret/") for k in pages) and "Nobody may see this" not in "".join(pages.values())
    assert any("Secret" in w and "no design" in w for w in warnings)
    assert "https://acme.test/shop/sitemap.xml" in pages["sitemap-all.xml"]
    assert {x["id"] for x in json.loads(pages["api/v1/index.json"])["systems"]} == {"shop", "till"}
    assert '<a class="up" href="../index.html">' in pages["shop/index.html"]
    assert '<a class="up" href="../../index.html">' in pages["shop/parts/api.html"]
    assert "../till/index.html" in "".join(v for k, v in pages.items() if k.startswith("shop/"))


def test_code_in_the_texts_of_a_model_is_code_on_its_pages():
    text = """
        schema: arch-model/v1
        name: Shop
        elements: [{id: api, kind: system, type: system, name: API, description: "Reads `A < B` first."}]
        qualities: [{id: q, attribute: reliability, scenario: "`make` fails.", measure: "``ci`` says so."}]
    """
    files = site(loads(textwrap.dedent(text)), None, Setting())
    page = str(files["architecture.html"])
    assert "Reads <code>A &lt; B</code> first." in page
    assert "<code>make</code> fails." in page and "<code>ci</code> says so." in page
