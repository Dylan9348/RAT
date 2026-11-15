from pathlib import Path

import pytest

from rat.core.method import Method
from rat.sdk.request import RequestManager


class TestRequestManager:
    def test_save_writes_request_file(self, rat_project: Path, make_request):
        req = make_request(name="get-user")

        RequestManager.save(req)

        assert (rat_project / "requests" / "get-user.rat.yaml").is_file()

    def test_save_existing_without_replace_exits(self, rat_project: Path, make_request):
        RequestManager.save(make_request(name="get-user"))
        duplicate = make_request(name="get-user", endpoint="https://other.example.com")

        with pytest.raises(SystemExit) as exc_info:
            RequestManager.save(duplicate)

        assert exc_info.value.code == 1
        # The original file is untouched.
        original = RequestManager.get("get-user")
        assert original.endpoint == "https://api.example.com/users/1"

    def test_save_with_replace_overwrites(self, rat_project: Path, make_request):
        RequestManager.save(make_request(name="get-user"))
        replacement = make_request(name="get-user", method=Method.DELETE)

        RequestManager.save(replacement, replace=True)

        assert RequestManager.get("get-user").method == Method.DELETE

    def test_get_returns_saved_request(self, rat_project: Path, make_request):
        saved = make_request(name="get-user", method=Method.PUT)
        RequestManager.save(saved)

        assert RequestManager.get("get-user").method == Method.PUT

    def test_get_missing_request_exits(self, rat_project: Path):
        with pytest.raises(SystemExit) as exc_info:
            RequestManager.get("ghost")

        assert exc_info.value.code == 1

    def test_remove_deletes_request_file(self, rat_project: Path, make_request):
        RequestManager.save(make_request(name="get-user"))

        RequestManager.remove("get-user")

        assert not (rat_project / "requests" / "get-user.rat.yaml").exists()

    def test_exists_true_when_file_present(self, rat_project: Path):
        (rat_project / "get-user.rat.yaml").touch()

        assert RequestManager.exists("get-user") is True

    def test_exists_false_when_file_absent(self, rat_project: Path):
        assert RequestManager.exists("get-user") is False

    def test_get_list_returns_saved_names(self, rat_project: Path, make_request):
        RequestManager.save(make_request(name="get-user"))
        RequestManager.save(make_request(name="create-user"))
        # Files without the .rat.yaml suffix must be ignored.
        (rat_project / "requests" / "README.md").touch()

        names = RequestManager.get_list()

        assert sorted(names) == ["create-user", "get-user"]

    def test_get_list_empty_project(self, rat_project: Path):
        assert RequestManager.get_list() == []
