import sys

from colorama import Fore

from ..core import context
from ..core.request_body import BodyFieldType
from ..core.requests import Request, RequestStorage, is_valid_name
from ..helpers.formatting import Logger


class RequestManager:

    @staticmethod
    def save(req: Request, replace: bool=False):
        if not is_valid_name(req.name):
            Logger.error(f"invalid request name '{req.name}'")
            sys.exit(1)

        req_file = context.get_rat_directory() / "requests" / f"{req.name}.rat.yaml"
        if req_file.is_file() and not replace:
            Logger.error(f"request '{req.name}' already exists")
            sys.exit(1)

        RequestStorage.save(req)

    @staticmethod
    def get(req_name: str) -> Request:
        req = RequestStorage.load(req_name)

        if req is None:
            Logger.error(f"request '{req_name}' doesn't exist")
            sys.exit(1)

        return req

    @classmethod
    def remove(cls, req_name: str):
        req = cls.get(req_name)

        req.route.unlink()


    @classmethod
    def edit(cls, old_name: str, new_req: Request):
        if not cls.exists(old_name):
            Logger.error(f"request '{old_name}' doesn't exist")
            sys.exit(1)

        if new_req.name != old_name and cls.exists(new_req.name):
            Logger.error(f"request '{new_req.name}' already exists")
            sys.exit(1)

        cls.save(new_req, replace=True)

        if new_req.name != old_name:
            cls.remove(old_name)

    @staticmethod
    def exists(req_name: str) -> bool:
        req_file = context.get_rat_directory() / "requests" / f"{req_name}.rat.yaml"

        return req_file.is_file()

    @staticmethod
    def get_list() -> list[str]:
        req_dir = context.get_rat_directory() / "requests"
        req_names_list = []

        for req in req_dir.iterdir():
            if not req.is_file():
                continue

            if not req.name.endswith(".rat.yaml"):
                continue

            if len(req.name) < 9:
                # TODO: THROW AN EXCEPTION AND REMOVE ELSE
                pass
            else:
                req_names_list.append(req.name[:-9])

        return req_names_list


def _format_body_value(value) -> str:
    if isinstance(value, BodyFieldType):
        return value.name

    if isinstance(value, dict):
        inner = ", ".join(f"{key}: {_format_body_value(item)}" for key, item in value.items())
        return f"{{{inner}}}"

    if isinstance(value, list):
        return f"[{', '.join(_format_body_value(item) for item in value)}]"

    return str(value)


def format_request(req: Request) -> str:
    """Render a request as a human readable summary."""
    lines = [f"{Fore.LIGHTWHITE_EX}{str(req.method)}{Fore.RESET} {req.endpoint}"]

    if req.description:
        lines.append(f"  {req.description}")

    if req.body_base:
        lines.append("")
        lines.append(f"{Fore.LIGHTBLACK_EX}BODY{Fore.RESET}")
        lines.extend(f"  {field}: {_format_body_value(value)}" for field, value in req.body_base.items())

    if req.headers_required:
        lines.append("")
        lines.append(f"{Fore.LIGHTBLACK_EX}HEADERS{Fore.RESET}")
        lines.extend(f"  - {header}" for header in req.headers_required)

    if req.authorization_type:
        lines.append("")
        lines.append(f"{Fore.LIGHTBLACK_EX}AUTHORIZATION{Fore.RESET}")
        lines.append(f"  {req.authorization_type} {req.authorization_value or ''}".rstrip())

    return "\n".join(lines)
