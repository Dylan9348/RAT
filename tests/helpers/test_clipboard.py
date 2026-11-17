"""Tests for rat.helpers.clipboard."""
import subprocess

from rat.helpers.clipboard import copy_to_clipboard


class TestCopyToClipboard:
    def test_uses_the_first_tool_found(self, monkeypatch):
        used = []
        captured = {}

        def fake_run(command, input=None, check=False):
            used.append(command)
            captured["input"] = input
            return subprocess.CompletedProcess(command, 0)

        monkeypatch.setattr("rat.helpers.clipboard.shutil.which", lambda name: "/usr/bin/xclip" if name == "xclip" else None)
        monkeypatch.setattr("rat.helpers.clipboard.subprocess.run", fake_run)

        assert copy_to_clipboard("hello") is True
        assert used == [("xclip", "-selection", "clipboard")]
        assert captured["input"] == b"hello"

    def test_tries_the_next_tool_when_one_fails(self, monkeypatch):
        attempts = []

        def fake_run(command, input=None, check=False):
            attempts.append(command)

            if command[0] == "pbcopy":
                raise subprocess.CalledProcessError(1, command)

            return subprocess.CompletedProcess(command, 0)

        monkeypatch.setattr("rat.helpers.clipboard.shutil.which", lambda name: f"/usr/bin/{name}")
        monkeypatch.setattr("rat.helpers.clipboard.subprocess.run", fake_run)

        assert copy_to_clipboard("hello") is True
        assert attempts[0] == ("pbcopy",)
        assert attempts[1] == ("wl-copy",)

    def test_returns_false_when_no_tool_is_available(self, monkeypatch):
        monkeypatch.setattr("rat.helpers.clipboard.shutil.which", lambda name: None)

        assert copy_to_clipboard("hello") is False
