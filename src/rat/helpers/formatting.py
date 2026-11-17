from colorama import Fore


class Logger:
    @staticmethod
    def _print(fore: str, type: str, message: str) -> None:
        print(f"{fore}{type}{Fore.RESET} {message}")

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
    def success(cls, message: str) -> None:
        cls._print(Fore.CYAN, "SUCCESS", message)

    @classmethod
    def raw(cls, message: str) -> None:
        """Print a message without prefix or color, for machine readable output."""
        print(message)
