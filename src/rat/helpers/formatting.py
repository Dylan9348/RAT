import sys

from colorama import Fore


class Logger:
    @staticmethod
    def _print(fore: str, type: str, message: str) -> None:
        print(f"[{fore}{type}{Fore.RESET}] {message}")

    @classmethod
    def log(cls, message: str) -> None:
        cls._print(Fore.LIGHTBLACK_EX, "LOG", message)

    @classmethod
    def error(cls, message: str) -> None:
        cls._print(Fore.RED, "ERROR", message)

    @classmethod
    def warn(cls, message: str) -> None:
        cls._print(Fore.YELLOW, "WARNING", message)

    @classmethod
    def ok(cls, message: str) -> None:
        cls._print(Fore.CYAN, "OK", message)

    @classmethod
    def raw(cls, message: str) -> None:
        """Print a message without prefix or color, for machine readable output."""
        print(message)

    @classmethod
    def clear_line(cls) -> None:
        """Move up one line and erase it, so a prompt can be replaced in place."""
        if not sys.stdout.isatty():
            return

        print("\033[1A\033[2K\r", end="", flush=True)
