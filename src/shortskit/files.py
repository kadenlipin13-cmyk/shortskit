"""Local input and atomic output helpers."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from . import ShortsError


def read(path: Path) -> str:
    with path.open("rb") as stream:
        data = stream.read(4_000_001)
    if len(data) > 4_000_000:
        raise ShortsError(f"{path} exceeds the 4 MB text limit")
    return data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")


@contextmanager
def staged(target: Path, force: bool, sources: tuple[Path, ...]) -> Iterator[Path]:
    """Publish only complete files. Keep the staging area on the same volume."""
    if target.is_symlink() or (target.exists() and not target.is_file()):
        raise ShortsError(f"Expected a regular output file: {target}")
    if target.exists():
        if any(target.samefile(p) for p in sources):
            raise ShortsError(f"Refusing to replace an input: {target}")
        if not force:
            raise ShortsError(f"{target} already exists. Choose another name or pass --force")
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as tmp:
        result = Path(tmp).resolve() / ("out" + target.suffix)
        yield result
        if force:
            os.replace(result, target)
        else:
            # A competing writer must never be overwritten during a long render.
            os.link(result, target)
