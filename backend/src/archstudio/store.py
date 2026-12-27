"""Reading and writing models: YAML text, and a folder of `*.arch.yml` files.

The files are the database. They are meant to be read and edited by hand and kept in git, so
a save keeps the comments a person wrote, and a save based on a stale copy is refused.
"""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
from collections.abc import Iterable, Iterator
from contextlib import suppress
from functools import lru_cache
from io import StringIO
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.error import YAMLError

from .model import Model, ModelError, Problem, find_problems

SUFFIX = ".arch.yml"
MODEL_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,79}$")
IDENTITY = ("id", "name", "path", "from")


class NotFound(LookupError):
    """No model has that id."""


class Conflict(RuntimeError):
    """The file changed since the caller read it, or it already exists."""


def _yaml() -> YAML:
    y = YAML()
    y.width = 110
    y.indent(mapping=2, sequence=4, offset=2)
    return y


def parse(data: Any) -> Model:
    """Validate a plain document. Raises ModelError with every problem."""
    try:
        model = Model.model_validate(data)
    except ValidationError as e:
        raise ModelError(
            [
                Problem(field=_field(x["loc"]), code=x["type"], message=x["msg"].removeprefix("Value error, "))
                for x in e.errors(include_url=False, include_context=False, include_input=False)
            ]
        ) from e
    if problems := find_problems(model):
        raise ModelError(problems)
    return model


def _field(loc: tuple[int | str, ...]) -> str:
    out = ""
    for part in loc:
        out += f"[{part}]" if isinstance(part, int) else f".{part}" if out else str(part)
    return out or "document"


def loads(text: str) -> Model:
    try:
        data = YAML(typ="safe", pure=True).load(text)
    except YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        where = f"line {mark.line + 1}" if mark else "document"
        raise ModelError([Problem(field=where, code="yaml", message=getattr(e, "problem", None) or str(e))]) from e
    if not isinstance(data, dict):
        raise ModelError([Problem(field="document", code="yaml", message="expected a mapping at the top level")])
    return parse(data)


def dumps(model: Model, previous: str | None = None) -> str:
    """The model as YAML. Given the previous text, keep its comments and key order."""
    y, document = _yaml(), model.document()
    body: Any = document
    if previous:
        old = y.load(previous)
        if isinstance(old, CommentedMap):
            _merge(old, document)
            body = old
    out = StringIO()
    y.dump(body, out)
    return out.getvalue()


def _merge(old: CommentedMap, new: dict[str, Any]) -> None:
    for key in [k for k in old if k not in new]:
        del old[key]
    for key, value in new.items():
        old[key] = _merged(old.get(key), value)


def _merged(old: Any, new: Any) -> Any:
    if isinstance(old, CommentedMap) and isinstance(new, dict):
        _merge(old, new)
        return old
    if isinstance(old, CommentedSeq) and isinstance(new, list):
        if old == new:
            return old
        known = {_identity(x): x for x in old if isinstance(x, CommentedMap)}
        items = [_merged(known.get(_identity(x)), x) if isinstance(x, dict) else x for x in new]
        same_order = [_identity(x) for x in old] == [_identity(x) for x in items]
        if same_order:
            for i, x in enumerate(items):
                old[i] = x
            return old
        fresh = CommentedSeq(items)
        fresh.fa.set_flow_style() if old.fa.flow_style() else fresh.fa.set_block_style()
        return fresh
    return old if old == new and type(old) is type(new) else new


def _identity(x: Any) -> Any:
    if not isinstance(x, dict):
        return x
    return tuple(str(x.get(k)) for k in (*IDENTITY, "to", "kind", "method", "element") if k in x)


@lru_cache(maxsize=256)
def _seen(text: str) -> Model:
    """A list is asked for every few seconds, and most files are as they were."""
    return loads(text)


def revision(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


class Workspace:
    """A folder of models."""

    def __init__(self, root: Path):
        self.root = root

    def path(self, model_id: str) -> Path:
        if not MODEL_ID.match(model_id):
            raise NotFound(model_id)
        return self.root / f"{model_id}{SUFFIX}"

    def ids(self) -> list[str]:
        if not self.root.is_dir():
            return []
        found = (p.name.removesuffix(SUFFIX) for p in self.root.glob(f"*{SUFFIX}"))
        return sorted(i for i in found if MODEL_ID.match(i))

    def text(self, model_id: str) -> str:
        try:
            return self.path(model_id).read_text(encoding="utf-8")
        except FileNotFoundError as e:
            raise NotFound(model_id) from e
        except UnicodeDecodeError as e:
            raise ModelError([Problem(field="file", code="not_text", message="The file is not UTF-8 text")]) from e

    def each(self, ids: Iterable[str]) -> Iterator[tuple[str, Model | ModelError]]:
        """Models to look at, not to change, or why one cannot be read.

        A file that went away since it was listed is left out.
        """
        for id in ids:
            try:
                yield id, _seen(self.text(id))
            except ModelError as e:
                yield id, e
            except NotFound:
                continue

    def read(self, model_id: str) -> tuple[Model, str]:
        text = self.text(model_id)
        return loads(text), revision(text)

    def landscapes(self) -> list[Model]:
        """Models whose systems have designs of their own."""
        out = []
        for id in self.ids():
            # Most models link to no design, and a look at the text is much quicker than reading them all.
            if len(re.findall(r"^\s*(?:- )?design:|[{,]\s*design:", self.text(id), re.M)) < 2:
                continue
            with suppress(ModelError):  # a file that cannot be read is reported where it is opened
                out.append(self.read(id)[0])
        return out

    def around(self, model_id: str) -> tuple[Model | None, str]:
        """The landscape that has this design in it, and which of its systems it is."""
        for model in self.landscapes() if model_id else []:
            for e in model.elements:
                if e.design == model_id and not e.external:
                    return model, e.id
        return None, ""

    def create(self, model_id: str, model: Model) -> str:
        path = self.path(model_id)
        if path.exists():
            raise Conflict(f"a model with the id '{model_id}' already exists")
        return self._write(path, dumps(model))

    def save(self, model_id: str, model: Model, base: str) -> str:
        """Write the model if the file is still at revision `base`. Returns the new revision."""
        previous = self.text(model_id)
        if revision(previous) != base:
            raise Conflict(f"'{model_id}' changed on disk since you opened it")
        return self._write(self.path(model_id), dumps(model, previous))

    def save_text(self, model_id: str, text: str, base: str) -> str:
        """Write hand-edited YAML exactly as typed, once it is known to be a valid model."""
        loads(text)
        if revision(self.text(model_id)) != base:
            raise Conflict(f"'{model_id}' changed on disk since you opened it")
        return self._write(self.path(model_id), text)

    def delete(self, model_id: str, base: str | None = None) -> None:
        """Remove the file. Given `base`, only when it is still at that revision."""
        if base not in (None, revision(self.text(model_id))):
            raise Conflict(f"'{model_id}' changed on disk since you opened it")
        self.path(model_id).unlink()

    def _write(self, path: Path, text: str) -> str:
        self.root.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=self.root, prefix=".tmp-", suffix=SUFFIX)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
            os.chmod(temp, 0o644)
            os.replace(temp, path)
        except BaseException:
            Path(temp).unlink(missing_ok=True)
            raise
        return revision(text)
