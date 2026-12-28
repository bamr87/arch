"""What every extractor shares: a safe view of a source tree, and a builder that merges finds."""

from __future__ import annotations

import fnmatch
import os
import re
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from functools import cache
from pathlib import Path, PurePosixPath
from typing import Any

from ..model import Decision, Element, Entity, EntityField, Model, Operation, Relation, is_secret, slug

SKIP_DIRS = frozenset(
    (
        *(".git", ".hg", ".venv", "venv", "node_modules", "site-packages", "vendor", "third_party"),
        *("dist", "build", "out", "target", "coverage", "_site", ".next", ".terraform", "migrations"),
        *("__pycache__", ".tox", ".mypy_cache", ".ruff_cache", ".pytest_cache", ".claude"),
    )
)
# Folders whose files describe something other than the system: what tests it, and how others might use it.
ASIDE = re.compile(r"(^|/)(tests?|e2e|__tests__|fixtures|examples?|evidence)/")
# A file to copy from is not the system either. A Helm chart keeps its real manifests under this name.
TEMPLATES = re.compile(r"(^|/)templates?/")
MAX_FILE = 1_000_000
MAX_FILES = 20_000
NAME = 120  # the longest name the model takes


@cache
def _any(patterns: tuple[str, ...]) -> Callable[[str], object] | None:
    return re.compile("|".join(map(fnmatch.translate, patterns))).match if patterns else None


class Ignore:
    """One `.gitignore`: the last line that matches decides, and `!` takes a path back in."""

    def __init__(self, place: str, text: str):
        self.place = place
        self.rules: list[tuple[re.Pattern[str], bool, bool]] = []
        for line in text.splitlines():
            x = re.sub(r"(?<!\\)\s+$", "", line)
            if not x or x.startswith("#"):
                continue
            back, x = x.startswith("!"), x.removeprefix("!")
            folder, x = x.endswith("/"), x.rstrip("/")
            start = "" if "/" in x else "(?:.*/)?"  # a slash ties a pattern to the folder of the file
            if x:
                self.rules.append((re.compile(start + _shape(x.lstrip("/"))), folder, not back))
        self.any = re.compile("|".join(f"(?:{r.pattern})" for r, _, _ in self.rules)) if self.rules else None

    def says(self, path: str) -> bool | None:
        """Whether a path is ignored, or None when no line is about it. A folder ends in a slash."""
        x = path.removeprefix(self.place)
        name = x.rstrip("/")
        if self.any is None or not self.any.fullmatch(name):
            return None
        return next(
            (out for r, folder, out in reversed(self.rules) if (x != name or not folder) and r.fullmatch(name)), None
        )


def _shape(pattern: str) -> str:
    """A pattern of git as a regular expression: a star stops at a slash, and two of them do not."""
    out = ""
    for x in re.findall(r"^\*\*/|/\*\*/|/\*\*$|\*+|\?|\[[!^]?\]?[^\]]*\]|\\.|.", pattern):
        if x in ("**/", "/**/"):
            out += "(?:.*/)?" if x == "**/" else "/(?:.*/)?"
        elif x == "/**":
            out += "/.*"
        elif x[0] == "*":
            out += "[^/]*"
        elif x == "?":
            out += "[^/]"
        elif x[0] == "[" and len(x) > 2:
            out += "[" + re.sub(r"^[!^]", "^", x[1:-1]).replace("[", r"\[") + "]"
        else:
            out += re.escape(x[1:] if len(x) == 2 and x[0] == "\\" else x)
    return out


def _ignored(held: list[Ignore], path: str) -> bool:
    """The file nearest to the path decides."""
    return next((said for x in reversed(held) if (said := x.says(path)) is not None), False)


class SourceTree:
    """Read-only text files by relative path, from a folder or from an upload.

    A folder is walked without following symlinks, and nothing outside it is ever opened. What git ignores is
    not part of a repository: a laptop then reads the same files as CI, and nobody's notes end up on a site.
    `.archignore` lists, in the same way, what is in a repository and not a part of its design.
    """

    def __init__(self, root: Path | None = None, files: dict[str, str] | None = None):
        self.root = root.resolve() if root else None
        self._files = {str(PurePosixPath(k)).lstrip("/"): v for k, v in (files or {}).items()}
        self._paths: list[str] | None = None
        self.truncated = False

    @property
    def name(self) -> str:
        return self.root.name if self.root else "upload"

    def paths(self) -> list[str]:
        if self._paths is None:
            self._paths = sorted(self._files) if self.root is None else self._walk(self.root)
        return self._paths

    def _walk(self, root: Path) -> list[str]:
        out: list[str] = []
        rules: dict[str, list[Ignore]] = {}
        for folder, dirs, names in os.walk(root, followlinks=False):
            here = Path(folder)
            place = "" if here == root else f"{here.relative_to(root).as_posix()}/"
            above = rules.get(place.rstrip("/").rpartition("/")[0], []) if place else []
            said = "\n".join(self.read(place + n) for n in (".gitignore", ".archignore") if n in names)
            own = Ignore(place, said) if said else None
            rules[place.rstrip("/")] = held = [*above, own] if own else above
            # A nested repository is somebody else's code: model it from its own root.
            dirs[:] = sorted(
                d
                for d in dirs
                if d not in SKIP_DIRS and not _ignored(held, f"{place}{d}/") and not (here / d / ".git").exists()
            )
            for n in sorted(names):
                if n == ".git" or _ignored(held, place + n):
                    continue
                if len(out) >= MAX_FILES:
                    self.truncated = True
                    return out
                out.append(place + n)
        return out

    def glob(self, *patterns: str) -> list[str]:
        """Paths whose file name, or whole path when the pattern has a slash, matches."""
        whole = _any(tuple(x for x in patterns if "/" in x))
        name = _any(tuple(x for x in patterns if "/" not in x))
        return [p for p in self.paths() if (name and name(p.rsplit("/", 1)[-1])) or (whole and whole(p))]

    def read(self, path: str, limit: int = MAX_FILE) -> str:
        """The text of a file, or an empty string when it is missing, binary, linked out or too big."""
        if self.root is None:
            return self._files.get(path, "")
        full = self.root / path
        try:
            if full.is_symlink() or not full.resolve().is_relative_to(self.root) or full.stat().st_size > limit:
                return ""
            return full.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return ""

    def is_link(self, path: str) -> bool:
        return self.root is not None and (self.root / path).is_symlink()

    def data(self, path: str, limit: int = MAX_FILE) -> bytes:
        """The bytes of a file, under the same rules. An upload holds text only."""
        if self.root is None:
            return self._files.get(path, "").encode()
        full = self.root / path
        try:
            if full.is_symlink() or not full.resolve().is_relative_to(self.root) or full.stat().st_size > limit:
                return b""
            return full.read_bytes()
        except OSError:
            return b""

    def folders(self, path: str) -> list[str]:
        """Names of the folders directly inside a path, without walking the whole tree."""
        if self.root is None:
            prefix = f"{path}/"
            return sorted({p[len(prefix) :].split("/")[0] for p in self._files if p.startswith(prefix)})
        base = self.root / path
        return sorted(p.name for p in base.iterdir() if p.is_dir()) if base.is_dir() else []


class Builder:
    """Collects finds from several extractors into one model, merging what they agree is the same."""

    def __init__(self, name: str, tree: SourceTree):
        self.tree = tree
        self.model = Model(name=name or "Untitled")
        self.elements: dict[str, Element] = {}
        self.relations: dict[str, Relation] = {}
        self.entities: dict[str, Entity] = {}
        self.operations: dict[str, Operation] = {}
        self.decisions: dict[str, Decision] = {}
        self.folders: dict[str, str] = {}
        self.warnings: list[str] = []
        self.unread: list[str] = []

    def warn(self, message: str) -> None:
        if message not in self.warnings:
            self.warnings.append(message)

    @contextmanager
    def reading(self, path: str) -> Iterator[None]:
        """Keep going when a file is not shaped the way its format says. What was found before that stays."""
        try:
            yield
        except (AttributeError, IndexError, KeyError, TypeError, ValueError, RecursionError) as e:
            self.warn(f"{path}: read only in part, something in it has an unexpected shape ({type(e).__name__})")

    def sources(self, *patterns: str) -> list[str]:
        """Matching files that describe the system itself, not its tests, fixtures or examples."""
        charts = {p.rpartition("/")[0] for p in self.tree.glob("Chart.yaml")}

        def aside(path: str) -> bool:
            m = TEMPLATES.search(path)
            return bool(ASIDE.search(path) or (m and path[: m.start()] not in charts))

        return [p for p in self.tree.glob(*patterns) if not aside(p)]

    def element(self, id: str, **fields: Any) -> str:
        """Add an element, or fill the gaps of the one already there. Returns its id."""
        key = slug(id)
        have = self.elements.get(key)
        fields = _fitted(fields)
        if have is None:
            fields["name"] = fields.get("name") or id.strip()[:NAME] or key
            self.elements[key] = Element(id=key, **fields)
            return key
        kind = fields.get("kind", have.kind)
        if (kind == "node") != (have.kind == "node"):
            # A place and a thing that runs there can share a name. They are still two elements.
            return self.element(f"{key[:70]}-{kind}", **{"name": id, **fields})
        for name, value in fields.items():
            current = getattr(have, name)
            if name in ("tags", "runs_on"):
                setattr(have, name, [*current, *(x for x in value if x not in current)])
            elif name in ("env", "properties"):
                setattr(have, name, {**value, **current})
            elif current in (None, "") or (name == "type" and current == "service"):
                setattr(have, name, value)
        return key

    def relate(self, start: str, end: str, kind: str = "uses", /, **fields: Any) -> None:
        if start == end or start not in self.elements or end not in self.elements:
            return
        r = Relation.model_validate({"from": start, "to": end, "kind": kind, **fields})
        # A specific relation says more than "uses", so it replaces it rather than doubling the line.
        same = [x for x in self.relations.values() if (x.from_, x.to) == (start, end)]
        if kind == "uses" and same:
            for x in same:
                x.technology = x.technology or r.technology
            return
        for x in same:
            if x.kind == "uses":
                r.technology, r.label = r.technology or x.technology, r.label or x.label
                del self.relations[x.key]
        self.relations.setdefault(r.key, r)

    def entity(self, id: str, **fields: Any) -> str:
        key = slug(id)
        have = self.entities.get(key)
        if have is None:
            fields["name"] = str(fields.get("name") or id)[:NAME]
            self.entities[key] = Entity(id=key, **fields)
        elif not have.fields:
            have.fields = fields.get("fields", [])
        return key

    def operation(self, **fields: Any) -> None:
        o = Operation(**fields)
        key = f"{o.element}:{operation_key(o.method, o.path)}"
        if have := self.operations.get(key):
            have.request, have.response = have.request or o.request, have.response or o.response
            have.many = have.many or o.many
        self.operations.setdefault(key, o)

    def owner_of(self, path: str) -> str | None:
        """The container whose folder holds this path, nearest folder first."""
        folder = PurePosixPath(path)
        for parent in [folder, *folder.parents]:
            if (key := str(parent)) in self.folders:
                return self.folders[key]
        return None

    def store_for(self, path: str) -> str | None:
        """The one database that can hold this code's tables. None when there is a choice to make."""
        databases = [e.id for e in self.elements.values() if e.type == "database" and e.technology not in NOT_SQL]
        owner = self.owner_of(path)
        used = [r.to for r in self.relations.values() if r.from_ == owner and r.to in databases]
        return used[0] if len(used) == 1 else databases[0] if len(databases) == 1 else None

    def build(self) -> Model:
        entities = self.entities
        for e in entities.values():
            for f in e.fields:
                if f.ref:
                    f.ref = _fix_ref(f.ref, entities)
        m = self.model
        m.elements = _parents_first(self.elements)
        m.relations = sorted(self.relations.values(), key=lambda r: (r.from_, r.to, r.kind))
        m.entities = sorted(entities.values(), key=lambda e: e.id)
        m.operations = sorted(self.operations.values(), key=lambda o: (o.element, o.path, o.method))
        m.decisions = sorted(self.decisions.values(), key=lambda d: d.source)
        return m


def operation_key(method: str, path: str) -> str:
    """One operation, whatever it calls its parameters: the code and its OpenAPI file may use two names."""
    return f"{method}:{re.sub(r'{[^}]*}', '{}', '/' + path.lstrip('/')).rstrip('/')}"


def whole(value: Any, low: int, high: int) -> int | None:
    """A number the model can hold. Code also has `${PORT}`, `<port>` and names there, which say nothing."""
    try:
        n = int(str(value))
    except ValueError:
        return None
    return n if low <= n <= high else None


def _fitted(fields: dict[str, Any]) -> dict[str, Any]:
    out = dict(fields)
    if "name" in out:
        out["name"] = str(out["name"] or "").strip()[:NAME]
    for name, low, high in (("port", 1, 65535), ("replicas", 0, 1000)):
        if name in out:
            out[name] = whole(out[name], low, high)
    return out


def _parents_first(elements: dict[str, Element]) -> list[Element]:
    out: list[Element] = []

    def walk(parent: str | None) -> None:
        for e in sorted((e for e in elements.values() if e.parent == parent), key=lambda e: e.id):
            out.append(e)
            walk(e.id)

    walk(None)
    return out


def _fix_ref(ref: str, entities: dict[str, Entity]) -> str | None:
    """Point a foreign key at the field it means. `orders` and `orders.` mean its primary key."""
    name, _, field = ref.partition(".")
    entity = entities.get(slug(name))
    if entity is None:
        return None
    names = [f.name for f in entity.fields]
    if field in names:
        return f"{entity.id}.{field}"
    pk = next((f.name for f in entity.fields if f.pk), None)
    return f"{entity.id}.{pk}" if pk else None


# --------------------------------------------------------------------------- recognising things

REFERENCE = re.compile(r"^\$\{?[A-Za-z_][A-Za-z0-9_]*(:?[-?+][^}]*)?\}?$")


def safe_env(env: dict[str, Any]) -> dict[str, str]:
    """Settings fit to keep in a committed model: a secret becomes a reference to its name."""
    out: dict[str, str] = {}
    for name, raw in env.items():
        value = "" if raw is None else str(raw)
        out[str(name)] = f"${{{name}}}" if is_secret(str(name), value) or REFERENCE.match(value) else value
    return out


IMAGES: tuple[tuple[str, str, str], ...] = (
    (r"postgis|pgvector|timescale|postgres", "database", "PostgreSQL"),
    (r"mysql|mariadb|percona", "database", "MySQL"),
    (r"mongo", "database", "MongoDB"),
    (r"neo4j", "database", "Neo4j"),
    (r"clickhouse", "database", "ClickHouse"),
    (r"cockroach", "database", "CockroachDB"),
    (r"mssql|sqlserver", "database", "SQL Server"),
    (r"influx", "database", "InfluxDB"),
    (r"prometheus|mimir|loki|tempo", "database", ""),
    (r"redis|valkey|dragonfly", "cache", "Redis"),
    (r"memcached", "cache", "Memcached"),
    (r"rabbitmq", "queue", "RabbitMQ"),
    (r"kafka|redpanda", "queue", "Kafka"),
    (r"nats", "queue", "NATS"),
    (r"minio|seaweedfs", "storage", "S3"),
    (r"elasticsearch|opensearch", "search", "Elasticsearch"),
    (r"qdrant|weaviate|milvus|chroma", "search", "Vector store"),
    (r"meilisearch|typesense", "search", ""),
    (r"nginx|traefik|caddy|haproxy|envoy|kong", "gateway", ""),
    (r"ollama|vllm|llama\.cpp|text-generation-inference", "model", "Local LLM"),
)
# Technologies of a `database` that cannot hold the tables of an ORM or a SQL file.
NOT_SQL = frozenset(
    (
        *("MongoDB", "Neo4j", "InfluxDB", "Prometheus", "Mimir", "Loki", "Tempo"),
        *("DynamoDB", "Firestore", "Cosmos DB"),
    )
)
SCHEMES: dict[str, str] = {
    "postgres": "SQL",
    "postgresql": "SQL",
    "mysql": "SQL",
    "mongodb": "MongoDB",
    "redis": "RESP",
    "rediss": "RESP",
    "amqp": "AMQP",
    "amqps": "AMQP",
    "kafka": "Kafka",
    "nats": "NATS",
    "http": "HTTP",
    "https": "HTTPS",
    "grpc": "gRPC",
    "bolt": "Bolt",
}


def from_image(image: str) -> tuple[str, str] | None:
    """The role and technology of a well-known image."""
    name = image.split("@")[0].rsplit(":", 1)[0] if ":" in image.rsplit("/", 1)[-1] else image.split("@")[0]
    base = name.rsplit("/", 1)[-1].lower()
    if "exporter" in base:
        return None
    for pattern, kind, technology in IMAGES:
        if re.search(rf"(^|[-_]){pattern}|({pattern})($|[-_])", base):
            return kind, technology or base.replace("-", " ").title()
    return None


def from_name(name: str) -> str:
    """A role guessed from what someone called it. `service` when the name says nothing."""
    words = set(re.split(r"[-_.\s]+", name.lower()))
    for kind, hints in (
        ("worker", {"worker", "consumer", "celery", "sidekiq", "processor", "beat", "scheduler"}),
        (
            "job",
            {"cron", "job", "migrate", "migration", "migrations", "seed", "init", "test", "e2e"},
        ),
        ("webapp", {"web", "frontend", "ui", "client", "site", "www", "dashboard", "studio"}),
        ("gateway", {"gateway", "proxy", "ingress", "nginx", "edge"}),
        ("cli", {"cli"}),
    ):
        if words & hints:
            return kind
    return "service"


def role(name: str, image: str) -> tuple[str, str]:
    """Role and technology of something that runs, from its image and what it is called."""
    guess, known = from_name(name), from_image(image) if image else None
    # `db-init` runs the database's image to do one task; it is not a second database.
    return known if known and guess != "job" else (guess, "")


def kind_of_use(target: Element) -> str:
    """How a relation to this element should read when the source only says it is needed."""
    return "calls" if target.type in ("service", "webapp", "gateway", "function", "model") else "uses"


def sql_type(name: str) -> str:
    n = name.upper()
    for pattern, kind in (
        (r"UUID", "uuid"),
        (r"BIGINT|INT8|BIGSERIAL", "bigint"),
        (r"SERIAL|INT", "integer"),
        (r"DECIMAL|NUMERIC|MONEY", "decimal"),
        (r"FLOAT|DOUBLE|REAL", "float"),
        (r"BOOL|^BIT$", "boolean"),
        (r"TIMESTAMP|DATETIME", "datetime"),
        (r"DATE", "date"),
        (r"JSON", "json"),
        (r"BYTEA|BLOB|BINARY", "bytes"),
        (r"TEXT|CLOB", "text"),
    ):
        if re.search(pattern, n):
            return kind
    return "string"


def summary(tree: SourceTree) -> str:
    """What the repository says it is: the first paragraph of its README, in plain text."""
    text = re.sub(r"<!--.*?-->|^---\n.*?\n---\n", "", tree.read("README.md"), flags=re.S)
    for block in re.split(r"\n\s*\n", text):
        block = "\n".join(x for x in block.splitlines() if not re.match(r"\s*#", x)).strip()
        plain = re.sub(r"!\[[^\]]*\]\([^)]*\)|\[!\[.*?\)\]\([^)]*\)", "", block)
        plain = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", plain)
        plain = re.sub(r"\s+", " ", re.sub(r"^>\s?|\*\*|__|`", "", plain, flags=re.M)).strip()
        if len(plain) > 25 and plain[0] not in "<|-*{[=" and " " in plain:
            return shorten(plain)
    return ""


def shorten(text: str, limit: int = 240) -> str:
    """Whole sentences that fit, or the first words of one that does not."""
    if len(text) <= limit:
        return text
    end = max(text.rfind(x, 0, limit) for x in (". ", "! ", "? "))
    return text[: end + 1] if end > 40 else text[: text.rfind(" ", 0, limit - 1)] + "…"


def fields(items: Iterable[dict[str, Any]]) -> list[EntityField]:
    """Fields without duplicates, in the order found."""
    out: dict[str, EntityField] = {}
    for x in items:
        if name := str(x["name"])[:NAME]:
            out.setdefault(name, EntityField(**{**x, "name": name}))
    return list(out.values())
