"""Decisions that a repository has written down: architecture decision records in Markdown."""

from __future__ import annotations

import re
from pathlib import PurePosixPath

from ..model import Decision, slug
from .common import Builder, shorten

RECORD = re.compile(r"(^|/)(adrs?|decisions|decision-records)/(adr[-_ ]?)?\d{2,5}[-_ ][^/]+\.md$", re.I)
STATUS = ("proposed", "accepted", "rejected", "deprecated", "superseded")
SAYS = 700  # A design says what was decided. The record has the rest.


def records(b: Builder) -> None:
    known = {e.id for e in b.elements.values()}
    for path in b.sources("*.md"):
        # Documentation that collects the records of other repositories keeps them deeper inside `docs/`.
        if re.search(r"(^|/)docs/.*/docs/", path):
            continue
        if LOG.search(path):
            _log(b, path)
        if not RECORD.search(path):
            continue
        stem = re.sub(r"^(adr[-_ ]?)?(\d+)[-_ ]", "", PurePosixPath(path).stem, flags=re.I)
        number = re.search(r"\d+", PurePosixPath(path).stem)
        if "template" in stem.lower() or not (number and int(number[0])):
            continue
        text = re.sub(r"<!--.*?-->", "", b.tree.read(path), flags=re.S)
        head, parts = _parts(text)
        title = re.search(r"^#\s+(.+)$", head, re.M)
        id = slug(stem)
        if id in b.decisions:
            id = slug(f"{stem}-{PurePosixPath(path).parts[0]}")
        status, date = _state(head)
        b.decisions[id] = Decision(
            id=id,
            title=shorten(_title(title[1]) if title else stem.replace("-", " ").capitalize(), 200),
            status=status,
            date=date,
            context=_text(parts, "context", "problem", "background"),
            options=_options(parts),
            decision=_text(parts, "decision", "resolution"),
            consequences=_text(parts, "consequence", "outcome", "result"),
            elements=_about(b, text, known),
            source=path,
        )


LOG = re.compile(r"(^|/)(decisions|adrs?)\.md$", re.I)
ENTRY = re.compile(r"^(##+)\s+(.*?\bADR[-\s]?0*(\d+)\b.*)$", re.M | re.I)


def _log(b: Builder, path: str) -> None:
    """Decisions kept one after the other in one file, each under a heading with its number."""
    text = re.sub(r"<!--.*?-->", "", b.tree.read(path, 2_000_000), flags=re.S)
    found = list(ENTRY.finditer(text))
    known = {e.id for e in b.elements.values()}
    ends = [x.start() for x in found[1:]] + [len(text)]
    for entry, end in zip(found, ends, strict=False):
        body = text[entry.end() : end]
        title = re.split(r"\bADR[-\s]?\d+\b\W*", entry[2], maxsplit=1, flags=re.I)[1] or entry[2]
        id = slug(f"adr-{entry[3]}-{title}")
        status, _ = _state(body)
        dated = re.search(r"\d{4}-\d{2}-\d{2}", entry[2])
        b.decisions[id] = Decision(
            id=id,
            title=shorten(title.strip(), 200),
            status=status,
            date=dated[0] if dated else "",
            decision=_text({"decision": body}, "decision"),
            elements=_about(b, body, known),
            source=f"{path}:{text.count(chr(10), 0, entry.start()) + 1}",
        )


def _title(line: str) -> str:
    return re.sub(r"^(ADR[-\s]*)?[\[(]?\d+[\])]?\s*[:.—–-]*\s*", "", line.strip(), flags=re.I) or line.strip()


def _parts(text: str) -> tuple[str, dict[str, str]]:
    """What stands before the first section, and each section by its heading."""
    pieces = re.split(r"^##\s+(.+)$", text, flags=re.M)
    return pieces[0], {h.strip().lower(): body for h, body in zip(pieces[1::2], pieces[2::2], strict=False)}


def _state(head: str) -> tuple[str, str]:
    said = re.search(r"^\W*status\W+(\w+)(.*)$", head, re.I | re.M)
    word = said[1].lower() if said else "accepted"
    status = word if word in STATUS else "proposed" if word in ("draft", "open", "pending", "deferred") else "accepted"
    dated = re.search(r"\bdate\W+(\d{4}-\d{2}-\d{2})", head, re.I) or re.search(r"\b(\d{4}-\d{2}-\d{2})\b", head)
    return status, dated[1] if dated else ""


def _text(parts: dict[str, str], *names: str) -> str:
    body = next((v for k, v in parts.items() if k.startswith(names)), "")
    # The names of a table's columns say nothing by themselves.
    body = re.sub(r"^\s*\|.*\|\s*\n(?=\s*\|[\s:|-]+\|\s*$)", "", body, flags=re.M)
    lines = []
    for line in body.splitlines():
        if re.match(r"^\s*\|", line):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if all(re.fullmatch(r":?-+:?", c) for c in cells) or not any(re.search(r"[a-z]{3}", c) for c in cells):
                continue
            line = "- " + next((c for c in cells if len(c) > 3), "")
        if re.match(r"^\s*(#|```)", line):
            continue
        lines.append(re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", line))
    out = ""
    for p in "\n".join(lines).split("\n\n"):
        block = _unwrapped(p)
        if not block or re.fullmatch(r"\*\*\w+(\s\w+)?:?\*\*:?", block[0]):
            continue  # a word or two in bold is a heading
        room = SAYS - len(out)
        whole = [x for i, x in enumerate(block) if sum(len(y) + 1 for y in block[: i + 1]) <= room]
        # A first sentence that is too long is cut, and so is one that the text before has announced.
        if not whole and (not out or out.endswith(":")):
            whole = [shorten(block[0], max(room, 200))]
        if whole:
            out = f"{out}\n\n{'\n'.join(whole)}".strip()
        if len(whole) < len(block):
            break
    return out


def _unwrapped(paragraph: str) -> list[str]:
    """A paragraph on one line, and every item of a list on its own."""
    out: list[str] = []
    for line in paragraph.splitlines():
        text = " ".join(line.split())
        if not text:
            continue
        if item := re.match(r"^(\s*)([-*+]|\d+[.)])\s", line):
            out.append(("  " if len(item[1]) > 1 and out else "") + text)
        elif out:
            out[-1] += f" {text}"
        else:
            out.append(text)
    return out


def _options(parts: dict[str, str]) -> list[str]:
    body = next((v for k, v in parts.items() if k.startswith(("alternative", "option", "considered"))), "")
    items = re.findall(r"^(?:[-*]|\d+\.)\s+(.+(?:\n[ \t]+\S.*)*)", body, re.M)
    plain = [re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", " ".join(x.split())) for x in items]
    return [shorten(x, 300) for x in plain if len(x) > 3][:8]


def _about(b: Builder, text: str, known: set[str]) -> list[str]:
    """The parts a record names: by their id in code quotes, or by a path inside their folder."""
    quoted = {q.strip().removeprefix("./").rstrip("/") for q in re.findall(r"`([^`\n]{2,120})`", text)}
    out = [e.id for e in b.elements.values() if e.id in known and e.kind == "container" and {e.id, e.name} & quoted]
    for e in b.elements.values():
        if e.kind == "component" and e.source and any(q == e.source or q.startswith(f"{e.source}/") for q in quoted):
            out.append(e.id)
    return list(dict.fromkeys(out))[:8]
