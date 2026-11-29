from dataclasses import dataclass

from colorama import Fore


@dataclass
class PathParam:
    """A `{name}` placeholder inside a request endpoint."""

    name: str
    route: str

    @property
    def placeholder(self) -> str:
        """The text that appears in the route, for example `{id}`."""
        return f"{{{self.name}}}"

    def _replace(self, value: str) -> str:
        """Replace this parameter's placeholder with `value` inside the route."""
        return self.route.replace(self.placeholder, value)

    def highlight(self, color: str = Fore.CYAN) -> str:
        """The full route with this parameter's placeholder highlighted."""
        return self._replace(f"{color}{self.placeholder}{Fore.RESET}")

    def fill(self, value: object) -> str:
        """The full route with this parameter's placeholder replaced by `value`."""
        return self._replace(str(value))
