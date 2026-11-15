from pathlib import Path

from rat.helpers.directory import find, mkdirs


class TestFind:
    def test_finds_directory_in_cwd(self, tmp_path: Path, monkeypatch):
        (tmp_path / ".RAT").mkdir()
        monkeypatch.chdir(tmp_path)

        assert find(".RAT") == tmp_path / ".RAT"

    def test_searches_upwards(self, tmp_path: Path, monkeypatch):
        (tmp_path / ".RAT").mkdir()
        nested = tmp_path / "a" / "b" / "c"
        nested.mkdir(parents=True)
        monkeypatch.chdir(nested)

        assert find(".RAT") == tmp_path / ".RAT"

    def test_returns_none_when_absent(self, tmp_path: Path, monkeypatch):
        monkeypatch.chdir(tmp_path)

        assert find(".RAT") is None

    def test_directory_named_like_file_does_not_match(self, tmp_path: Path, monkeypatch):
        (tmp_path / ".RAT").touch()  # file, not dir
        monkeypatch.chdir(tmp_path)

        assert find(".RAT") is None


class TestMkdirs:
    def test_creates_children(self, tmp_path: Path):
        mkdirs(tmp_path, ["requests", "envs"])

        assert (tmp_path / "requests").is_dir()
        assert (tmp_path / "envs").is_dir()

    def test_existing_children_are_left_alone(self, tmp_path: Path):
        (tmp_path / "requests").mkdir()
        (tmp_path / "requests" / "marker.txt").touch()

        mkdirs(tmp_path, ["requests"])

        assert (tmp_path / "requests" / "marker.txt").is_file()
