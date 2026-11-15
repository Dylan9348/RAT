from pathlib import Path

import pytest

from rat.core import context


class TestGetRatDirectory:
    def test_finds_project_directory(self, rat_project: Path):
        assert context.get_rat_directory() == rat_project

    def test_result_is_cached(self, rat_project: Path):
        first = context.get_rat_directory()
        second = context.get_rat_directory()

        assert first is second

    def test_exits_when_no_project_found(self, no_rat_project: Path):
        with pytest.raises(SystemExit) as exc_info:
            context.get_rat_directory()

        assert exc_info.value.code == 1

    def test_cache_reset_between_tests(self, rat_project: Path):
        # Each test using `rat_project` must get its own temp project,
        # not a stale cached one from a previous test.
        assert context.get_rat_directory() == rat_project
