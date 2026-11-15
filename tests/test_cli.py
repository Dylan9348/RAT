from click.testing import CliRunner

from rat.cli import cli


class TestCli:
    def test_help_shows_usage_and_commands(self):
        result = CliRunner().invoke(cli, ["--help"])

        assert result.exit_code == 0
        assert "Usage" in result.output
        assert "init" in result.output

    def test_version(self):
        result = CliRunner().invoke(cli, ["--version"])

        assert result.exit_code == 0
        assert "0.1.0" in result.output
