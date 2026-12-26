"""Extractors for sites, Go, Rust, Kotlin, Godot and firmware: what a manifest says, and the parts inside."""

from __future__ import annotations

import re
import tomllib
from collections import defaultdict
from collections.abc import Callable
from pathlib import PurePosixPath
from typing import Any

from .code import TESTS, claim
from .common import Builder
from .infra import yaml_documents


def _folder(path: str) -> str:
    return str(PurePosixPath(path).parent)


def _under(folder: str, name: str) -> str:
    return name if folder == "." else f"{folder}/{name}"


def _named(b: Builder, folder: str, fallback: str) -> str:
    return fallback if folder == "." else PurePosixPath(folder).name


def _own(b: Builder, pattern: str, folder: str, folders: set[str]) -> list[str]:
    """Files of one project: below its folder, and not below another project inside it."""
    out = []
    for p in b.tree.glob(pattern):
        nearest = next((str(x) for x in PurePosixPath(p).parents if str(x) in folders), None)
        if nearest == folder and not TESTS.search(p):
            out.append(p)
    return out


def _parts(
    b: Builder,
    owner: str,
    groups: dict[str, list[str]],
    language: str,
    says: Callable[[str], str],
    needs: Callable[[str], set[str]],
) -> None:
    """The components of a container, and which of them need each other. One part alone says nothing."""
    if len(groups) < 2:
        return
    ids = {
        name: b.element(
            f"{owner}-{name}",
            kind="component",
            type="module",
            name=name,
            technology=language,
            parent=owner,
            description=next((d for p in files if (d := says(b.tree.read(p)))), ""),
            source=files[0] if len(files) == 1 else _folder(files[0]),
        )
        for name, files in groups.items()
    }
    for name, files in groups.items():
        for p in files:
            for other in sorted(needs(b.tree.read(p))):
                if other in ids and other != name:
                    b.relate(ids[name], ids[other], "depends", source=p)


def _sentence(lines: list[str]) -> str:
    return " ".join(x.strip() for x in lines).split(". ")[0].strip()[:240]


# --------------------------------------------------------------------------- sites


def sites(b: Builder) -> None:
    paths = set(b.tree.paths())
    folders = {_folder(p) for p in paths}
    for path in b.sources("_config.yml"):
        here = _folder(path)
        text = b.tree.read(path)
        if m := re.search(r"^source\s*:\s*[\"']?([\w./-]+)", text, re.M):
            here = here if m[1] == "." else _under(here, m[1].removeprefix("./").rstrip("/"))
        marks = ("Gemfile", "index.html", "index.md", "_layouts", "_posts", "_includes")
        if not any(_under(here, x) in paths or _under(here, x) in folders for x in marks):
            continue
        with b.reading(path):
            for config in yaml_documents(b, path)[:1]:
                if config.get("title") or config.get("theme") or config.get("remote_theme"):
                    _jekyll(b, path, here, config, folders)
    for path in b.sources("mkdocs.yml"):
        here, text = _folder(path), b.tree.read(path)
        # Its configuration often holds Python tags, so only the plain lines at the top level are read.
        said = dict(re.findall(r"^(site_\w+)\s*:\s*[\"']?(.*?)[\"']?\s*$", text, re.M))
        if said.get("site_name"):
            _site(
                b, here, said["site_name"], "MkDocs", said.get("site_description", ""), said.get("site_url", ""), path
            )


def _site(b: Builder, folder: str, title: str, technology: str, about: str, url: str, path: str) -> str:
    known = folder in b.folders
    owner = claim(b, folder, _named(b, folder, "site"), type="webapp", source=path)
    b.element(
        owner,
        type="webapp",
        technology=technology,
        description=re.sub(r"\s+", " ", about).strip()[:240],
        url=url if url.startswith("https://") else "",
    )
    if not known and title.strip():
        b.elements[owner].name = title.strip()[:120]
    return owner


def _jekyll(b: Builder, path: str, here: str, config: dict[str, Any], folders: set[str]) -> None:
    def said(name: str) -> str:
        value = config.get(name)
        return value if isinstance(value, str) else ""

    url = said("url").rstrip("/") + said("baseurl")
    owner = _site(b, here, said("title"), "Jekyll", said("description"), url, path)
    theme = said("remote_theme").split("@")[0]
    if re.fullmatch(r"[\w.-]+/[\w.-]+", theme) and theme.rsplit("/", 1)[-1].lower() != b.tree.name.lower():
        other = b.element(theme, kind="system", type="system", name=theme, external=True)
        b.relate(owner, other, "depends", label="theme", technology="Jekyll", source=path)
    collections = config.get("collections")
    home = _under(here, said("collections_dir")) if said("collections_dir") else here
    for name in collections if isinstance(collections, dict | list) else []:
        if (source := _under(home, f"_{name}")) in folders:
            b.element(
                f"{owner}-{name}",
                kind="component",
                type="module",
                name=str(name),
                technology="Jekyll collection",
                parent=owner,
                source=source,
            )


# --------------------------------------------------------------------------- Go

GO_SERVES = re.compile(r"\.?ListenAndServe|\bgin\.(New|Default)\(|\becho\.New\(|\bfiber\.New\(|\bgrpc\.NewServer\(")
GO_ROUTE = re.compile(r"\.(?:HandleFunc|Handle)\(\s*\"(?:(GET|POST|PUT|PATCH|DELETE)\s+)?(/[^\"\s]*)\"")
GO_VERB = re.compile(r"\.(GET|POST|PUT|PATCH|DELETE|Get|Post|Put|Patch|Delete)\(\s*\"(/[^\"\s]*)\"")


def go(b: Builder) -> None:
    modules = {_folder(p): p for p in b.sources("go.mod")}
    for folder, manifest in modules.items():
        module = re.search(r"^module\s+(\S+)", b.tree.read(manifest), re.M)
        files = [p for p in _own(b, "*.go", folder, set(modules)) if not p.endswith("_test.go")]
        if not module or not files:
            continue
        text = {p: b.tree.read(p) for p in files}
        mains = [p for p in files if re.search(r"^package main\b", text[p], re.M)]
        serves = any(GO_SERVES.search(x) for x in text.values())
        name = re.sub(r"/v\d+$", "", module[1]).rsplit("/", 1)[-1]
        owner = claim(
            b,
            folder,
            name,
            type="service" if serves else "cli" if mains else "library",
            technology="Go",
            description=next((d for p in [*mains, *files] if (d := _go_says(text[p]))), ""),
            source=manifest,
        )
        groups: dict[str, list[str]] = defaultdict(list)
        base = "" if folder == "." else f"{folder}/"
        for p in files:
            if part := _go_part(_folder(p.removeprefix(base))):
                groups[part].append(p)

        def needs(source: str, module: str = module[1]) -> set[str]:
            return {_go_part(x) for x in re.findall(rf"\"{re.escape(module)}/([^\"]+)\"", source)}

        _parts(b, owner, dict(groups), "Go", _go_says, needs)
        for p, source in text.items():
            for m in [*GO_ROUTE.finditer(source), *(GO_VERB.finditer(source) if serves else [])]:
                line = source.count("\n", 0, m.start()) + 1
                b.operation(element=owner, method=(m[1] or "GET").upper(), path=m[2], source=f"{p}:{line}")


def _go_part(folder: str) -> str:
    """`internal/store/sql` is part of `store`. The folder of the module itself is not a part."""
    names = [x for x in folder.split("/") if x not in (".", "internal", "pkg", "cmd")]
    return names[0] if names else ""


def _go_says(text: str) -> str:
    m = re.search(r"((?:^//.*\n)+)package \w+", text, re.M)
    lines = [x.removeprefix("//") for x in m[1].splitlines() if not x.startswith("//go:")] if m else []
    return _sentence(lines)


# --------------------------------------------------------------------------- Rust

RUST_SERVES = frozenset(("axum", "actix-web", "rocket", "warp", "tonic", "hyper", "poem"))


def rust(b: Builder) -> None:
    crates = {_folder(p): p for p in b.sources("Cargo.toml")}
    found: dict[str, tuple[str, dict[str, Any]]] = {}
    for folder, manifest in crates.items():
        try:
            data = tomllib.loads(b.tree.read(manifest))
        except tomllib.TOMLDecodeError:
            b.warn(f"{manifest}: not readable as TOML")
            continue
        package = data.get("package")
        if not isinstance(package, dict) or not isinstance(package.get("name"), str):
            continue
        needs = data.get("dependencies") if isinstance(data.get("dependencies"), dict) else {}
        files = _own(b, "*.rs", folder, set(crates))
        runs = "bin" in data or any(
            p.removeprefix(_under(folder, "")).startswith(("src/main.rs", "src/bin/")) for p in files
        )
        about = package.get("description")
        owner = claim(
            b,
            folder,
            package["name"],
            type="service" if RUST_SERVES & set(needs) else "cli" if runs else "library",
            technology="Rust",
            description=about if isinstance(about, str) else "",
            source=manifest,
        )
        found[folder] = owner, needs
        base = _under(folder, "src/")
        groups: dict[str, list[str]] = defaultdict(list)
        for p in files:
            part = p.removeprefix(base).split("/")[0].removesuffix(".rs")
            if p.startswith(base) and part not in ("main", "lib", "bin"):
                groups[part].append(p)
        own_name = re.escape(package["name"].replace("-", "_"))

        def uses(source: str, own: str = own_name) -> set[str]:
            return set(re.findall(rf"\b(?:crate|super|{own})::(\w+)", source))

        _parts(b, owner, dict(groups), "Rust", _rust_says, uses)
    for folder, (owner, needs) in found.items():
        for spec in needs.values():
            if isinstance(spec, dict) and isinstance(spec.get("path"), str):
                target = _resolve(folder, spec["path"])
                if target in found:
                    b.relate(owner, found[target][0], "depends", label="crate", source=crates[folder])


def _rust_says(text: str) -> str:
    return _sentence([x[3:] for x in re.findall(r"^//!.*$", text, re.M)[:4]])


def _resolve(folder: str, path: str) -> str:
    out: list[str] = []
    for x in [*folder.split("/"), *path.split("/")]:
        if x == ".." and out:
            out.pop()
        elif x not in ("", ".", ".."):
            out.append(x)
    return "/".join(out) or "."


# --------------------------------------------------------------------------- Kotlin and Java


def gradle(b: Builder) -> None:
    for path in b.sources("settings.gradle.kts", "settings.gradle"):
        here, text = _folder(path), b.tree.read(path)
        listed = [
            x
            for call in re.findall(r"\binclude\s*\(?([^)\n]*)", text)
            for x in re.findall(r"[\"'](:?[\w:.-]+)[\"']", call)
        ]
        root = re.search(r"rootProject\.name\s*=\s*[\"']([^\"']+)", text)
        ids: dict[str, str] = {}
        builds: dict[str, str] = {}
        for module in [*(x.lstrip(":") for x in listed), ""]:
            folder = _under(here, module.replace(":", "/")) if module else here
            build = next((x for n in ("build.gradle.kts", "build.gradle") if (x := b.tree.read(_under(folder, n)))), "")
            # The root of a build with modules only configures them.
            if not build or (not module and listed):
                continue
            name = module.rsplit(":", 1)[-1] if module else root[1] if root else _named(b, folder, "app")
            kind, technology = _gradle_kind(build)
            source = _under(folder, "build.gradle.kts") if b.tree.read(_under(folder, "build.gradle.kts")) else path
            ids[module] = claim(b, folder, name, type=kind, technology=technology, source=source)
            builds[module] = build
        for module, build in builds.items():
            for target in re.findall(r"project\(\s*(?:path\s*=\s*)?[\"']:([\w:.-]+)[\"']", build):
                if target in ids:
                    b.relate(ids[module], ids[target], "depends", label="module", source=path)


def _gradle_kind(build: str) -> tuple[str, str]:
    for pattern, kind, technology in (
        (r"com\.android\.application|androidApplication", "mobile", "Kotlin, Android"),
        (r"org\.springframework\.boot", "service", "Kotlin, Spring Boot"),
        (r"io\.ktor\.plugin|ktor-server", "service", "Kotlin, Ktor"),
        (r"multiplatform", "library", "Kotlin Multiplatform"),
        (r"\bapplication\b", "cli", "Kotlin"),
    ):
        if re.search(pattern, build):
            return kind, technology
    return "library", "Kotlin"


# --------------------------------------------------------------------------- Godot


def godot(b: Builder) -> None:
    projects = {_folder(p): p for p in b.sources("project.godot") if not re.search(r"(^|/)templates?/", p)}
    paths = b.tree.paths()
    ids: dict[str, str] = {}
    for folder, path in projects.items():
        said = dict(re.findall(r"^config/(\w+)=(.+)$", b.tree.read(path), re.M))
        version = re.search(r"\"(\d+\.\d+)\"", said.get("features", ""))
        title = said.get("name", "").strip('"')
        ids[folder] = claim(
            b,
            folder,
            _named(b, folder, title or "game"),
            type="desktop",
            technology=f"Godot {version[1]}" if version else "Godot",
            description=said.get("description", "").strip('"')[:240],
            source=path,
        )
        if title:
            b.elements[ids[folder]].name = title[:120]
    for folder, path in projects.items():
        for addon in set(re.findall(r"res://addons/([\w-]+)/", b.tree.read(path))):
            home = next((f for f in projects if f != folder and _under(f, f"addons/{addon}/plugin.cfg") in paths), None)
            if home and _under(folder, f"addons/{addon}/plugin.cfg") not in paths:
                b.relate(ids[folder], ids[home], "depends", label=addon, technology="Godot addon", source=path)


# --------------------------------------------------------------------------- firmware


def firmware(b: Builder) -> None:
    for path in b.sources("platformio.ini"):
        text = b.tree.read(path)
        said = {k: re.findall(rf"^{k}\s*=\s*(\S+)", text, re.M) for k in ("framework", "board")}
        names = [x.title() if k == "framework" else x for k in said for x in dict.fromkeys(said[k])]
        claim(
            b,
            _folder(path),
            _named(b, _folder(path), "firmware"),
            type="service",
            technology=", ".join(["C++", *names])[:120],
            description="Firmware that runs on the device.",
            source=path,
        )
