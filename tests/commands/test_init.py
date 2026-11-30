from click.testing import CliRunner

from rat.cli import cli


def test_init_creates_only_the_requests_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(cli, ["init"])

    assert result.exit_code == 0, result.output
    assert (tmp_path / ".RAT").is_dir()
    assert (tmp_path / ".RAT" / "requests").is_dir()
    assert not (tmp_path / ".RAT" / "environment").exists()
    assert not (tmp_path / ".RAT" / "scripts").exists()
