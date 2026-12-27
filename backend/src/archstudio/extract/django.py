"""The routes of a Django project, followed from its root URL file through `include()` and routers."""

from __future__ import annotations

import ast
import re
from collections import defaultdict
from collections.abc import Iterator

from .common import Builder

READ, CREATE, REPLACE, CHANGE, REMOVE = "GET", "POST", "PUT", "PATCH", "DELETE"
METHODS = (READ, CREATE, REPLACE, CHANGE, REMOVE)
# What the ready-made views of Django and of the REST framework answer to.
VIEWS = {
    "ListAPIView": (READ,), "RetrieveAPIView": (READ,), "CreateAPIView": (CREATE,), "DestroyAPIView": (REMOVE,),
    "UpdateAPIView": (REPLACE, CHANGE), "ListCreateAPIView": (READ, CREATE),
    "RetrieveUpdateAPIView": (READ, REPLACE, CHANGE), "RetrieveDestroyAPIView": (READ, REMOVE),
    "RetrieveUpdateDestroyAPIView": (READ, REPLACE, CHANGE, REMOVE),
    "TemplateView": (READ,), "ListView": (READ,), "DetailView": (READ,), "RedirectView": (READ,),
    "CreateView": (READ, CREATE), "UpdateView": (READ, CREATE), "DeleteView": (READ, CREATE),
    "FormView": (READ, CREATE), "LoginView": (READ, CREATE), "LogoutView": (CREATE,),
    "TokenObtainPairView": (CREATE,), "TokenRefreshView": (CREATE,), "TokenVerifyView": (CREATE,),
    "SpectacularAPIView": (READ,), "SpectacularSwaggerView": (READ,), "SpectacularRedocView": (READ,),
}  # fmt: skip
# The actions of a view set: the method, and whether it is about one item.
ACTIONS = {
    "list": (READ, False), "create": (CREATE, False), "retrieve": (READ, True),
    "update": (REPLACE, True), "partial_update": (CHANGE, True), "destroy": (REMOVE, True),
}  # fmt: skip
SETS = {
    "ModelViewSet": tuple(ACTIONS), "ReadOnlyModelViewSet": ("list", "retrieve"), "ListModelMixin": ("list",),
    "CreateModelMixin": ("create",), "RetrieveModelMixin": ("retrieve",),
    "UpdateModelMixin": ("update", "partial_update"), "DestroyModelMixin": ("destroy",),
}  # fmt: skip
SAY = {
    "list": "List",
    "create": "Create",
    "retrieve": "Read",
    "update": "Replace",
    "partial_update": "Change",
    "destroy": "Delete",
}
Found = ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef


def routes(b: Builder, trees: dict[str, ast.Module]) -> None:
    roots = []
    for path in trees:
        if m := re.search(r"^ROOT_URLCONF\s*=\s*[\"']([\w.]+)[\"']", b.tree.read(path), re.M):
            roots += [u for u in [_module(m[1], path, trees)] if u]
    project = _Project(b, trees)
    for root in dict.fromkeys(roots):
        with b.reading(root):
            project.follow(root, "", ())


def _module(name: str, near: str, trees: dict[str, ast.Module]) -> str | None:
    """The file of a dotted module name, the nearest one when several folders have it."""
    end = name.replace(".", "/") + ".py"
    return max((p for p in trees if p == end or p.endswith(f"/{end}")), key=lambda p: _shared(p, near), default=None)


def _shared(a: str, b: str) -> int:
    n = 0
    for x, y in zip(a.split("/"), b.split("/"), strict=False):
        if x != y:
            break
        n += 1
    return n


class _Project:
    def __init__(self, b: Builder, trees: dict[str, ast.Module]):
        self.b, self.trees = b, trees
        self.named: dict[str, list[tuple[str, Found]]] = defaultdict(list)
        for path, tree in trees.items():
            for node in tree.body:
                if isinstance(node, Found):
                    self.named[node.name].append((path, node))
        self.seen: set[tuple[str, str]] = set()

    def find(self, name: str, near: str, module: str = "") -> tuple[str, Found] | None:
        """The class or function of this name: from the module that is named, else the nearest one."""

        def fit(x: tuple[str, Found]) -> tuple[bool, int]:
            return bool(module) and x[0].removesuffix(".py").endswith(module), _shared(x[0], near)

        return max(self.named.get(name, []), key=fit, default=None)

    def view(self, node: ast.expr, path: str) -> tuple[str, Found] | None:
        """What `views.orders` or an imported `orders` in a URL file is."""
        if isinstance(node, ast.Attribute):
            return self.find(node.attr, path, "/" + _name(node.value))
        came = self.imported(path, _name(node))
        return self.find(came[1], path, came[0].removesuffix(".py")) if came else self.find(_name(node), path)

    def follow(self, path: str, prefix: str, inside: tuple[str, ...]) -> None:
        """Every route of a URL file, below a prefix."""
        if path in inside:
            return
        tree = self.trees[path]
        for node in tree.body:
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
                call = node.value
                if ast.unparse(call.func) in ("urlpatterns.append", "urlpatterns.extend") and call.args:
                    more = call.args[0]
                    self.patterns(
                        more if _name(call.func) == "extend" else ast.List([more]), path, prefix, (*inside, path)
                    )
                continue
            value = node.value if isinstance(node, ast.Assign | ast.AugAssign | ast.AnnAssign) else None
            target = node.targets[0] if isinstance(node, ast.Assign) else getattr(node, "target", None)
            if value is not None and isinstance(target, ast.Name) and target.id == "urlpatterns":
                self.patterns(value, path, prefix, (*inside, path))

    def patterns(self, value: ast.expr, path: str, prefix: str, inside: tuple[str, ...]) -> None:
        if isinstance(value, ast.BinOp):
            self.patterns(value.left, path, prefix, inside)
            self.patterns(value.right, path, prefix, inside)
        elif isinstance(value, ast.List | ast.Tuple):
            for x in value.elts:
                if isinstance(x, ast.Starred):
                    self.patterns(x.value, path, prefix, inside)
                else:
                    self.pattern(x, path, prefix, inside)
        elif isinstance(value, ast.Attribute) and value.attr == "urls" and isinstance(value.value, ast.Name):
            self.router(value.value.id, path, prefix)
        elif isinstance(value, ast.Name) and (said := self.assigned(path, value.id)):
            self.patterns(said[1], said[0], prefix, inside)

    def pattern(self, node: ast.expr, path: str, prefix: str, inside: tuple[str, ...]) -> None:
        if not (isinstance(node, ast.Call) and len(node.args) > 1 and _name(node.func) in ("path", "re_path", "url")):
            return
        where = node.args[0]
        if not (isinstance(where, ast.Constant) and isinstance(where.value, str)):
            return
        more = where.value if _name(node.func) == "path" else _plain(where.value)
        if prefix and more and not prefix.endswith("/") and not more.startswith("/"):
            # The file is included twice, for the address without the last slash too. That one is only for "".
            return
        here = prefix + more
        view = node.args[1]
        if isinstance(view, ast.Call) and _name(view.func) == "include" and view.args:
            what = view.args[0]
            if isinstance(what, ast.Tuple) and what.elts:
                what = what.elts[0]
            if isinstance(what, ast.Constant):
                if (file := _module(str(what.value), path, self.trees)) is not None:
                    self.follow(file, here, inside)
            else:
                self.patterns(what, path, here, inside)
            return
        for method, summary, source in self.answers(view, path):
            self.add(method, here, summary, source, path)

    def assigned(self, path: str, name: str) -> tuple[str, ast.expr] | None:
        """What a name stands for, in this file or in the one it is imported from."""
        for node in self.trees[path].body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
                return path, node.value
        if came := self.imported(path, name):
            return self.assigned(*came)
        return None

    def imported(self, path: str, name: str) -> tuple[str, str] | None:
        """The file a name comes from, and what it is called there."""
        for node in self.trees[path].body:
            if isinstance(node, ast.ImportFrom):
                for a in node.names:
                    if (a.asname or a.name) == name:
                        up = path.split("/")[: -node.level] if node.level else []
                        file = "/".join([*up, *(node.module or "").split(".")]) + ".py"
                        found = file if node.level else _module(node.module or "", path, self.trees)
                        return (found, a.name) if found in self.trees and found != path else None
        return None

    def router(self, name: str, path: str, prefix: str) -> None:
        """The view sets registered on a router, in this file or in the one it is imported from."""
        if came := self.imported(path, name):
            self.router(came[1], came[0], prefix)
        for node in ast.walk(self.trees[path]):
            if not (isinstance(node, ast.Call) and _name(node.func) == "register" and len(node.args) > 1):
                continue
            where = node.args[0]
            if (
                isinstance(node.func, ast.Attribute)
                and _name(node.func.value) == name
                and isinstance(where, ast.Constant)
            ):
                found = self.view(node.args[1], path)
                if found and isinstance(found[1], ast.ClassDef):
                    here = _plain(str(where.value)).strip("/")
                    self.view_set(found[0], found[1], f"{prefix}{here}/" if here else prefix, path)

    def view_set(self, file: str, node: ast.ClassDef, here: str, path: str) -> None:
        line = list(self.line(file, node))
        bases = {b for _, c in line for b in _bases(c)}
        does = {a for b in bases for a in SETS.get(b, ())}
        methods = {
            x.name: (f, x)
            for f, c in reversed(line)
            for x in c.body
            if isinstance(x, ast.FunctionDef | ast.AsyncFunctionDef)
        }
        does |= set(ACTIONS) & set(methods)
        allowed = _allowed(line)
        thing = here.rstrip("/").rsplit("/", 1)[-1].replace("-", " ").replace("_", " ")
        for action in ACTIONS:
            method, one = ACTIONS[action]
            if action in does and method in allowed:
                source = (
                    f"{methods[action][0]}:{methods[action][1].lineno}"
                    if action in methods
                    else f"{file}:{node.lineno}"
                )
                self.add(
                    method,
                    here + ("{id}/" if one else ""),
                    f"{SAY[action]} {'one of ' if one else ''}{thing}",
                    source,
                    path,
                )
        for name, (f, x) in methods.items():
            for d in x.decorator_list:
                if isinstance(d, ast.Call) and _name(d.func) == "action":
                    said = {k.arg: k.value for k in d.keywords}
                    one = isinstance(said.get("detail"), ast.Constant) and bool(said["detail"].value)  # type: ignore[union-attr]
                    url = said.get("url_path")
                    last = str(url.value) if isinstance(url, ast.Constant) else name
                    for method in _listed(said.get("methods")) or [READ]:
                        self.add(
                            method, f"{here}{'{id}/' if one else ''}{_plain(last)}/", _says(x), f"{f}:{x.lineno}", path
                        )

    def answers(self, view: ast.expr, path: str) -> Iterator[tuple[str, str, str]]:
        """Method, summary and source of everything a view answers to."""
        while isinstance(view, ast.Call) and _name(view.func) != "as_view":
            # login_required(view), csrf_exempt(view)
            if not view.args:
                return
            view = view.args[0]
        if not isinstance(view, ast.Call):
            if _name(view) == "urls":  # admin.site.urls: somebody else's pages
                return
            found = self.view(view, path)
            if found and isinstance(found[1], ast.FunctionDef | ast.AsyncFunctionDef):
                for method in _function(found[1]):
                    yield method, _says(found[1]), f"{found[0]}:{found[1].lineno}"
            return
        name = _name(view.func.value) if isinstance(view.func, ast.Attribute) else ""
        found = self.view(view.func.value, path) if isinstance(view.func, ast.Attribute) else None
        if not found or not isinstance(found[1], ast.ClassDef):
            for method in VIEWS.get(name, ()):
                yield method, _words(name), path
            return
        file, node = found
        if view.args and isinstance(view.args[0], ast.Dict):
            for k, v in zip(view.args[0].keys, view.args[0].values, strict=True):
                if isinstance(k, ast.Constant) and isinstance(v, ast.Constant):
                    yield str(k.value).upper(), _words(str(v.value)), f"{file}:{node.lineno}"
            return
        line = list(self.line(file, node))
        own = {
            x.name.upper(): (f, x)
            for f, c in reversed(line)
            for x in c.body
            if isinstance(x, ast.FunctionDef | ast.AsyncFunctionDef)
        }
        ready = {m for _, c in line for base in _bases(c) for m in VIEWS.get(base, ())}
        for method in METHODS:
            if method in _allowed(line) and (method in own or method in ready):
                f, x = own.get(method, (file, node))
                yield method, _says(x) if ast.get_docstring(x) else _says(node), f"{f}:{x.lineno}"

    def line(self, file: str, node: ast.ClassDef, depth: int = 0) -> Iterator[tuple[str, ast.ClassDef]]:
        """The class and those of the project that it inherits from."""
        yield file, node
        for base in _bases(node):
            above = self.find(base, file)
            if above and isinstance(above[1], ast.ClassDef) and above[1] is not node and depth < 8:
                yield from self.line(above[0], above[1], depth + 1)

    def add(self, method: str, where: str, summary: str, source: str, path: str) -> None:
        route = "/" + re.sub(r"<(?:\w+:)?(\w+)>", r"{\1}", where).lstrip("/")
        # A path is often listed with and without its last slash.
        if method not in METHODS or (method, route.rstrip("/")) in self.seen or not (owner := self.b.owner_of(path)):
            return
        self.seen.add((method, route.rstrip("/")))
        self.b.operation(element=owner, method=method, path=route, summary=summary[:200], source=source)


def _name(node: ast.expr) -> str:
    return node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else ""


def _bases(node: ast.ClassDef) -> list[str]:
    return [_name(x.value if isinstance(x, ast.Subscript) else x) for x in node.bases]


def _listed(node: ast.expr | None) -> list[str]:
    items = node.elts if isinstance(node, ast.List | ast.Tuple | ast.Set) else []
    return [str(x.value).upper() for x in items if isinstance(x, ast.Constant)]


def _allowed(line: list[tuple[str, ast.ClassDef]]) -> set[str]:
    for _, c in line:
        for x in c.body:
            if isinstance(x, ast.Assign) and any(_name(t) == "http_method_names" for t in x.targets):
                return set(_listed(x.value))
    return set(METHODS)


def _function(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    for d in node.decorator_list:
        name = _name(d.func) if isinstance(d, ast.Call) else _name(d)
        if name in ("api_view", "require_http_methods"):
            return (_listed(d.args[0]) if isinstance(d, ast.Call) and d.args else []) or [READ]
        if name in ("require_GET", "require_safe"):
            return [READ]
        if name == "require_POST":
            return [CREATE]
    asked = {
        str(c.value)
        for n in ast.walk(node)
        if isinstance(n, ast.Compare) and isinstance(n.left, ast.Attribute) and n.left.attr == "method"
        for c in n.comparators
        if isinstance(c, ast.Constant)
    }
    return [READ, *(m for m in METHODS[1:] if m in asked)]


def _plain(pattern: str) -> str:
    """A regular expression of a URL, written as `path()` would."""
    text = re.sub(r"\(\?P<(\w+)>(?:[^()]|\([^()]*\))*\)", r"<\1>", pattern)
    return re.sub(r"[\^$?\\]", "", text)


def _words(name: str) -> str:
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", re.sub(r"(API)?View$", "", name)).replace("_", " ").strip()
    return text.capitalize()


def _says(node: Found) -> str:
    return (ast.get_docstring(node) or _words(node.name)).strip().split("\n")[0]
