"""Shared fixtures for the RAT test suite.

The `rat_project` fixture gives every test an isolated, disposable RAT
project (a `.RAT` directory inside a temp folder) and makes sure the
cached rat directory in `rat.core.context` does not leak between tests.
"""
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from rat.core import context
from rat.core.method import Method
from rat.core.requests import Request


def _reset_rat_context():
    context._rat_directory = None


@pytest.fixture
def rat_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Run the test inside an isolated RAT project.

    Yields the `.RAT` directory path.
    """
    rat_dir = tmp_path / ".RAT"
    (rat_dir / "requests").mkdir(parents=True)

    monkeypatch.chdir(tmp_path)
    _reset_rat_context()

    yield rat_dir

    _reset_rat_context()


@pytest.fixture
def no_rat_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Run the test in a temp dir *without* a `.RAT` folder."""
    monkeypatch.chdir(tmp_path)
    _reset_rat_context()

    yield tmp_path

    _reset_rat_context()


@pytest.fixture
def make_request() -> Callable[..., Request]:
    """Build `Request` objects with sensible defaults.

    Only `name` needs to be unique; everything else can be overridden
    per test.
    """
    counter = iter(range(1, 1000))

    def _factory(
        name: str | None = None,
        base_url: str = "https://api.example.com",
        endpoint: str = "/users/1",
        method: Method = Method.GET,
        **overrides,
    ) -> Request:
        if name is None:
            name = f"request-{next(counter)}"
        return Request(name=name, base_url=base_url, endpoint=endpoint, method=method, **overrides)

    return _factory
