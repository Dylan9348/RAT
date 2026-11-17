"""Copy text to the clipboard with the copy tools already installed on the system."""
import shutil
import subprocess

# One entry per known clipboard tool. The first one found on the system is used.
_COPY_COMMANDS = {
    "pbcopy": ("pbcopy",),
    "wl-copy": ("wl-copy",),
    "xclip": ("xclip", "-selection", "clipboard"),
    "xsel": ("xsel", "--clipboard", "--input"),
    "clip": ("clip",),
}


def copy_to_clipboard(text: str) -> bool:
    """Copy text to the system clipboard. Returns True when it worked."""
    for command_name, command in _COPY_COMMANDS.items():
        if shutil.which(command_name) is None:
            continue

        try:
            subprocess.run(command, input=text.encode(), check=True)
        except (OSError, subprocess.CalledProcessError):
            continue

        return True

    return False
