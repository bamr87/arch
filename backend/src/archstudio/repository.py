"""What a repository says about itself: its documents, its facts and its standing pages.

A design says how a system is built. This is the rest of what a reader needs, read the way extractors read
code: nothing is run, nothing outside the folder is opened, and what is marked as internal stays out.
"""

from __future__ import annotations

import fnmatch
import posixpath
import re
from collections import Counter
from collections.abc import Callable
from pathlib import PurePosixPath
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt
from pydantic import BaseModel, Field
from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from .extract.common import ASIDE, SourceTree

MAX_DOCUMENTS = 600
MAX_PICTURE = 5_000_000
PICTURES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".svg")


class Document(BaseModel):
    """One Markdown file that is meant for readers."""

    path: str
    title: str
    summary: str = ""
    tags: list[str] = Field(default_factory=list)
    facts: dict[str, str] = Field(default_factory=dict, description="Its type, audience, owner and review date.")
    words: int = 0
    links: list[str] = Field(default_factory=list, description="Files of the repository it links to or names.")
    body: str = Field("", description="Markdown, without the front matter.")


class Page(BaseModel):
    """A page every repository should have, and where this one has it."""

    id: str
    title: str
    says: str
    required: bool = False
    links: list[str] = Field(default_factory=list, description="Paths, or addresses. Empty when there is none.")


class Feature(BaseModel):
    """Something the repository does for the person using it, from its feature index (`features/v1`)."""

    id: str
    title: str
    says: str = ""
    status: str = ""
    path: str = Field("", description="Where it is in the code.")
    document: str = Field("", description="Where it is explained.")


class Repository(BaseModel):
    name: str
    slug: str = Field("", description="`owner/name` on GitHub.")
    license: str = ""
    version: str = ""
    languages: list[str] = Field(default_factory=list, description="Most used first.")
    workflows: dict[str, str] = Field(default_factory=dict, description="Path of a workflow to its name.")
    machine: dict[str, str] = Field(default_factory=dict, description="Files for programs and agents, to what each is.")
    owners: dict[str, str] = Field(default_factory=dict, description="Who reviews what: a pattern to its owners.")
    features: list[Feature] = Field(default_factory=list)
    pages: list[Page] = Field(default_factory=list)
    documents: list[Document] = Field(default_factory=list)
    pictures: dict[str, bytes] = Field(default_factory=dict, exclude=True, repr=False)
    paths: set[str] = Field(default_factory=set, exclude=True, repr=False)
    warnings: list[str] = Field(default_factory=list)

    @property
    def url(self) -> str:
        return f"https://github.com/{self.slug}" if self.slug else ""

    def at(self, path: str) -> str:
        """A file on GitHub. `path:12` is a line of it. Empty when the repository's address is not known."""
        file, _, line = path.partition(":")
        if not self.url or not file:
            return ""
        kind = "blob" if file in self.paths or "." in posixpath.basename(file) else "tree"
        return f"{self.url}/{kind}/HEAD/{file}" + (f"#L{line}" if line.isdigit() else "")


def designs_in(tree: SourceTree) -> list[str]:
    """The model files of a repository. A link to one is only another name for it, and is never opened."""
    return [p for p in tree.glob("*.arch.yml") if not ASIDE.search(p) and not tree.is_link(p)]


def design_in(tree: SourceTree, name: str = "") -> str:
    """The model file that describes this repository: the one with its name, or the only one there is."""
    found = designs_in(tree)
    wanted = {f"{x}.arch.yml" for x in (name, tree.name, origin(tree).partition("/")[2]) if x}
    named = [p for p in found if p.rsplit("/", 1)[-1] in wanted]
    return (named or (found if len(found) == 1 else [""]))[0]


def read_repository(tree: SourceTree, name: str = "", slug: str = "", live: str = "") -> Repository:
    """Read the documents and facts of a repository. `live` is the address of its site, when it has one."""
    slug = slug or origin(tree)
    paths = tree.paths()
    out = Repository(name=name or slug.partition("/")[2] or tree.name, slug=slug, paths=set(paths))
    out.languages = _languages(paths)
    out.license = _license(tree, paths)
    out.version = _version(tree)
    for path in tree.glob(".github/workflows/*.yml", ".github/workflows/*.yaml"):
        said = re.search(r"^name:\s*(.+?)\s*$", tree.read(path), re.M)
        out.workflows[path] = said[1].strip("'\"") if said else PurePosixPath(path).stem
    out.machine = {p: what for pattern, what in MACHINE.items() for p in tree.glob(pattern) if not ASIDE.search(p)}

    out.owners = _code_owners(tree)
    out.features = _features(tree, out)

    hidden = _ignored(tree)
    found = [p for p in tree.glob("*.md", "*.markdown") if _is_document(p) and not hidden(p)]
    found.sort(key=lambda p: (p.count("/") > 0, not p.startswith("docs/"), p.count("/"), p.lower()))
    if len(found) > MAX_DOCUMENTS:
        out.warnings.append(
            f"{len(found) - MAX_DOCUMENTS} of {len(found)} documents are left out: it reads {MAX_DOCUMENTS}"
        )
    pictures: set[str] = set()
    places = out.paths | {str(f) for p in paths for f in PurePosixPath(p).parents if str(f) != "."}
    for path in found[:MAX_DOCUMENTS]:
        text = tree.read(path)
        if kind := _secret(text):
            out.warnings.append(f"{path} is left out: it holds what looks like {kind}")
        elif doc := _document(path, text, places, pictures):
            out.documents.append(doc)
    if tree.truncated:
        out.warnings.append("The folder has too many files to read, so some documents may be missing")
    for path in sorted(pictures):
        if data := tree.data(path, MAX_PICTURE):
            out.pictures[path] = data
        else:
            out.warnings.append(f"{path} is left out: it is too big to publish, or empty")
    out.pages = _pages(out, tree, live)
    return out


# --------------------------------------------------------------------------- documents

ASIDE_FILES = re.compile(
    r"(^|/)((CLAUDE|GEMINI|copilot-instructions|PULL_REQUEST_TEMPLATE)\.md$|(ISSUE|PULL_REQUEST)_TEMPLATE/|_)", re.I
)
HEAD = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", re.S)
FACTS = ("type", "audience", "owner", "status", "last_reviewed", "date", "author")


def _is_document(path: str) -> bool:
    """The records at the root, everything below `docs/`, and the README of any folder."""
    if ASIDE_FILES.search(path) or ASIDE.search(path):
        return False
    folder, _, name = path.rpartition("/")
    if name == "SCHEMA.md" and folder:
        return False  # where files go in one folder, for the tool that checks it
    return folder in ("", ".github") or path.startswith("docs/") or name.lower() == "readme.md"


def _ignored(tree: SourceTree) -> Callable[[str], bool]:
    """What `.siteignore` lists: one pattern on a line, for a file, a folder or a name anywhere."""
    lines = (x.strip().strip("/") for x in tree.read(".siteignore").splitlines())
    patterns = [x for x in lines if x and not x.startswith("#")]

    def hidden(path: str) -> bool:
        parts = path.split("/")
        above = ["/".join(parts[: i + 1]) for i in range(len(parts))]
        return any(fnmatch.fnmatch(x, p) for p in patterns for x in (*above, *parts))

    return hidden


SECRETS = {
    "a private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "a GitHub token": r"\b(gh[pousr]_[A-Za-z0-9]{36,}|github_pat_\w{40,})",
    "an AI provider's key": r"\b(sk-ant-[\w-]{30,}|sk-(proj-)?[A-Za-z0-9]{40,}|xai-[A-Za-z0-9]{40,})",
    "an AWS key": r"\bAKIA[0-9A-Z]{16}\b",
    "a Slack token": r"\bxox[abprs]-\d[\w-]{20,}",
}


def _secret(text: str) -> str:
    return next((kind for kind, shape in SECRETS.items() if re.search(shape, text)), "")


def _document(path: str, text: str, places: set[str], pictures: set[str]) -> Document | None:
    meta, body = _front(text)
    said = {k: str(meta[k]).strip().lower() for k in ("site", "audience", "status", "published", "draft") if k in meta}
    if (
        said.get("site") == "exclude"
        or said.get("audience") == "internal"
        or said.get("status") == "draft"
        or said.get("published") == "false"
        or said.get("draft") == "true"
    ):
        return None
    title, summary, links, images = _outline(body)
    tags = meta.get("tags") or []
    tags = tags if isinstance(tags, list) else str(tags).split(",")
    named = PurePosixPath(path)
    fallback = named.parent.name if named.stem.lower() in ("readme", "index") and named.parent.name else named.stem
    pictures |= {p for x in images if (p := inside(path, x)) in places and p.lower().endswith(PICTURES)}
    near = dict.fromkeys(p for x in links if (p := inside(path, x)) and p != path and p in places)
    return Document(
        path=path,
        title=str(meta.get("title") or title or fallback.replace("-", " ").replace("_", " ")).strip(),
        summary=_short(str(meta.get("description") or summary)),
        tags=[t for x in tags if (t := str(x).strip())],
        facts={k: str(meta[k]) for k in FACTS if meta.get(k) not in (None, "", [])},
        words=len(re.findall(r"\w+", body)),
        links=list(near),
        body=body,
    )


def _front(text: str) -> tuple[dict, str]:
    found = HEAD.match(text)
    if not found:
        return {}, text
    try:
        meta = YAML(typ="safe", pure=True).load(found[1])
    except YAMLError:  # a template's placeholders are not YAML; the text after them still reads
        meta = {}
    return (meta if isinstance(meta, dict) else {}), text[found.end() :]


_reader = MarkdownIt("commonmark").enable("table")


def _outline(body: str) -> tuple[str, str, list[str], list[str]]:
    """The title, the sentence that sums it up, what it links to or names, and its pictures."""
    title = summary = ""
    links: list[str] = []
    images: list[str] = []
    tokens = _reader.parse(body)
    for i, t in enumerate(tokens):
        if t.type == "html_block":
            links += re.findall(r"<a\s[^>]*href=[\"']([^\"']+)", t.content)
            images += re.findall(r"<img\s[^>]*src=[\"']([^\"']+)", t.content)
        if t.type != "inline":
            continue
        opened = tokens[i - 1]
        if opened.type == "heading_open" and opened.tag == "h1" and not title:
            title = plain(t.children or [])
        elif opened.type == "paragraph_open" and not summary:
            summary = plain(t.children or []).strip()
        for x in t.children or []:
            if x.type == "link_open":
                links.append(str(x.attrs.get("href", "")))
            elif x.type == "image":
                images.append(str(x.attrs.get("src", "")))
            elif x.type == "code_inline" and "/" in x.content and " " not in x.content:
                links.append("/" + x.content.strip("/"))
            elif x.type == "html_inline":
                links += re.findall(r"<a\s[^>]*href=[\"']([^\"']+)", x.content)
                images += re.findall(r"<img\s[^>]*src=[\"']([^\"']+)", x.content)
    return title, summary, links, images


def plain(tokens: list) -> str:
    """The words of a line, without pictures and markup."""
    return "".join(
        " " if t.type in ("softbreak", "hardbreak") else t.content if t.type in ("text", "code_inline") else ""
        for t in tokens
    ).strip()


def inside(path: str, target: str) -> str:
    """The file of the repository that a link in `path` points at. Empty for an address or a place on the page."""
    try:
        parts = urlsplit(target.strip())
    except ValueError:
        return ""
    if parts.scheme or parts.netloc or not parts.path:
        return ""
    base = "" if parts.path.startswith("/") else posixpath.dirname(path)
    # Code quotes may name a line: `src/app.py:12`.
    found = posixpath.normpath(posixpath.join(base, re.sub(r":\d+(-\d+)?$", "", unquote(parts.path)).lstrip("/")))
    return "" if found.startswith("..") or found == "." else found


def _short(text: str, most: int = 220) -> str:
    text = " ".join(text.split())
    if len(text) <= most:
        return text
    cut = text[:most]
    stop = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
    return cut[: stop + 1] if stop > 60 else cut.rsplit(" ", 1)[0].rstrip(",;:") + "…"


# --------------------------------------------------------------------------- facts

LANGUAGES = {
    **{".py": "Python", ".ts": "TypeScript", ".tsx": "TypeScript", ".js": "JavaScript", ".jsx": "JavaScript"},
    **{".mjs": "JavaScript", ".rb": "Ruby", ".go": "Go", ".rs": "Rust", ".sh": "Shell", ".bash": "Shell"},
    **{".html": "HTML", ".css": "CSS", ".scss": "SCSS", ".sql": "SQL", ".tf": "OpenTofu", ".gd": "GDScript"},
    **{".kt": "Kotlin", ".java": "Java", ".swift": "Swift", ".c": "C", ".h": "C", ".cpp": "C++", ".hpp": "C++"},
    **{".cs": "C#", ".php": "PHP", ".lua": "Lua", ".liquid": "Liquid", ".ps1": "PowerShell"},
}
MACHINE = {
    "llms.txt": "What agents read first",
    "server.json": "MCP server",
    ".mcp.json": "MCP servers for a coding agent",
    "ai-ready.yml": "What it offers to agents",
    "openapi.json": "HTTP API",
    "openapi.yaml": "HTTP API",
    "openapi.yml": "HTTP API",
}
LICENSES = (
    ("MIT", r"\bMIT License\b|Permission is hereby granted, free of charge"),
    ("Apache-2.0", r"Apache License\s+Version 2\.0"),
    ("AGPL-3.0", r"GNU AFFERO GENERAL PUBLIC LICENSE"),
    ("LGPL-3.0", r"GNU LESSER GENERAL PUBLIC LICENSE"),
    ("GPL-3.0", r"GNU GENERAL PUBLIC LICENSE\s+Version 3"),
    ("GPL-2.0", r"GNU GENERAL PUBLIC LICENSE\s+Version 2"),
    ("MPL-2.0", r"Mozilla Public License,? (Version|v\.) 2"),
    ("BSD-3-Clause", r"Neither the name of"),
    ("CC-BY-4.0", r"Attribution 4\.0 International"),
    ("Unlicense", r"This is free and unencumbered software"),
)


def origin(tree: SourceTree) -> str:
    """`owner/name`, from where the checkout says it came from."""
    said = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(\.git)?/?\s*$", tree.read(".git/config"), re.M)
    return said[1] if said else ""


def _languages(paths: list[str]) -> list[str]:
    count = Counter(
        LANGUAGES[s] for p in paths if (s := PurePosixPath(p).suffix.lower()) in LANGUAGES and not ASIDE.search(p)
    )
    return [name for name, _ in sorted(count.items(), key=lambda x: (-x[1], x[0]))[:6]]


def _license(tree: SourceTree, paths: list[str]) -> str:
    for path in paths:
        if "/" not in path and path.upper().startswith(("LICENSE", "LICENCE", "COPYING")):
            text = tree.read(path)
            return next((id for id, shape in LICENSES if re.search(shape, text)), path)
    return ""


def _code_owners(tree: SourceTree) -> dict[str, str]:
    text = next((t for p in (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS") if (t := tree.read(p))), "")
    rows = (line.partition("#")[0].split() for line in text.splitlines())
    return {row[0]: " ".join(row[1:]) for row in rows if len(row) > 1}


def _features(tree: SourceTree, out: Repository) -> list[Feature]:
    path = next((p for p in ("features/features.yml", "docs/features/features.yml") if p in out.paths), "")
    if not path:
        return []
    try:
        data = YAML(typ="safe", pure=True).load(tree.read(path, 5_000_000))
    except YAMLError:
        out.warnings.append(f"{path} is not valid YAML, so its features are left out")
        return []
    rows = data.get("features") if isinstance(data, dict) else None
    return [
        Feature(
            id=str(x["id"]),
            title=" ".join(str(x["title"]).split()),
            says=_short(str(x.get("description") or "")),
            status=str(x.get("status") or ("shipped" if x.get("implemented") else "")),
            path=str(x.get("link") or "").strip("/").removeprefix("./"),
            document=str(x.get("docs") or "").partition("#")[0],
        )
        for x in (rows if isinstance(rows, list) else [])
        if isinstance(x, dict) and x.get("id") and x.get("title")
    ]


def _version(tree: SourceTree) -> str:
    said = re.search(r"^##\s+\[?v?(\d+\.\d+[\w.+-]*)\]?", tree.read("CHANGELOG.md"), re.M)
    for path, shape in (
        ("pyproject.toml", r"^version\s*=\s*\"([^\"]+)\""),
        ("package.json", r"^\s*\"version\":\s*\"([^\"]+)\""),
    ):
        said = said or re.search(shape, tree.read(path), re.M)
    return said[1] if said else ""


# --------------------------------------------------------------------------- the pages every repository should have

# The fleet's About standard, in its order: id, title, what it is for, required, and where it may be.
STANDING: tuple[tuple[str, str, str, bool, tuple[str, ...]], ...] = (
    ("identity", "What it is", "The name and one line that says what this is", True, ("README.md",)),
    ("mission", "Mission", "The direction it works towards", False, ("docs/constitution.md",)),
    ("docs", "Documentation", "The index of its documents", False, ("docs/README.md", "docs/index.md")),
    (
        "start",
        "Getting started",
        "How to install and use it",
        True,
        ("docs/getting-started.md", "docs/quickstart.md", "docs/guide.md", "docs/SETUP.md", "INSTALL.md"),
    ),
    (
        "contributing",
        "Contributing",
        "How to change it, for people and for agents",
        True,
        ("CONTRIBUTING.md", "AGENTS.md", "CODE_OF_CONDUCT.md"),
    ),
    (
        "governance",
        "Governance",
        "Its rules, and what it is meant to do",
        False,
        ("docs/constitution.md", "docs/amendments/README.md", "PRD.md", "features/features.yml"),
    ),
    (
        "roadmap",
        "Roadmap",
        "What comes next",
        False,
        ("ROADMAP.md", "docs/ROADMAP.md", "BACKLOG.md", "docs/BACKLOG.md", "_data/roadmap.yml"),
    ),
    ("changelog", "Changelog", "What changed, and when", True, ("CHANGELOG.md",)),
    ("security", "Security and support", "How to report a problem", False, ("SECURITY.md", "SUPPORT.md")),
    ("license", "License", "What you may do with it", True, ("LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING")),
    ("live", "Live site", "Where it runs", False, ()),
)
START = re.compile(
    r"^##+\s+.*\b(quick ?start|getting started|usage|install(ation|ing)?|set ?up|run it)\b.*$", re.M | re.I
)


def _pages(repo: Repository, tree: SourceTree, live: str) -> list[Page]:
    out = []
    for id, title, says, required, places in STANDING:
        links = [p for x in places for p in (x, f".github/{x}") if p in repo.paths]
        if id == "start" and (said := START.search(tree.read("README.md"))):
            links.insert(0, f"README.md#{anchor(said[0].lstrip('# '))}")
        if id == "changelog" and not links and repo.url:
            links = [f"{repo.url}/commits"]
        if id == "live" and live:
            links = [live]
        out.append(Page(id=id, title=title, says=says, required=required, links=links))
    return out


def anchor(heading: str) -> str:
    """The name GitHub gives a heading, so links to a place on a page keep working."""
    text = re.sub(r"[`*]|\[([^\]]*)\]\([^)]*\)", r"\1", heading).strip().lower()
    return re.sub(r"[^\w\- ]", "", text).replace(" ", "-")
