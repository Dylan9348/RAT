import json
import sys
import time

import requests
from colorama import Fore
from requests import Response

from ..core import context
from ..core.request_body import BodyFieldType
from ..core.requests import Request, RequestStorage, _normalize_base_url, is_valid_name
from ..helpers.formatting import Logger


class RequestManager:

    @staticmethod
    def save(req: Request, replace: bool=False):
        if not is_valid_name(req.name):
            Logger.error(f"invalid request name \"{req.name}\"")
            sys.exit(1)

        req_file = context.get_rat_directory() / "requests" / f"{req.name}.rat.yaml"
        if req_file.is_file() and not replace:
            Logger.error(f"request \"{req.name}\" already exists")
            sys.exit(1)

        RequestStorage.save(req)

    @staticmethod
    def get(req_name: str) -> Request:
        try:
            req = RequestStorage.load(req_name)
        except ValueError as error:
            Logger.error(f'request "{req_name}": {error}')
            sys.exit(1)

        if req is None:
            Logger.error(f"request \"{req_name}\" doesn't exist")
            sys.exit(1)

        return req

    @classmethod
    def remove(cls, req_name: str):
        req = cls.get(req_name)

        req.route.unlink()


    @classmethod
    def edit(cls, old_name: str, new_req: Request):
        if not cls.exists(old_name):
            Logger.error(f"request \"{old_name}\" doesn't exist")
            sys.exit(1)

        if new_req.name != old_name and cls.exists(new_req.name):
            Logger.error(f"request \"{new_req.name}\" already exists")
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
        if not req_dir.is_dir():
            Logger.error('the "requests" directory does not exist; run `rat init` first')
            sys.exit(1)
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

        return sorted(req_names_list)

    @staticmethod
    def send(
        req: Request,
        body: dict | list | None = None,
        headers: dict | None = None,
        base_url: str | None = None,
    ) -> Response:
        """Send the request and return the raw response.

        `base_url` overrides the base URL saved in the request when it is
        given. The endpoint and query string are always appended to it.
        """
        base = _normalize_base_url(base_url) if base_url is not None else req.base_url
        target = f"{base}{req.endpoint}{req._parse_query_params()}"

        try:
            return requests.request(req.method, target, json=body, headers=headers, timeout=20)
        except requests.RequestException as error:
            Logger.error(f"could not send the request: {error}")
            sys.exit(1)


def _format_body_value(value) -> str:
    if isinstance(value, BodyFieldType):
        return value.name

    if isinstance(value, dict):
        inner = ", ".join(f"{key}: {_format_body_value(item)}" for key, item in value.items())
        return f"{{{inner}}}"

    if isinstance(value, list):
        inner = ", ".join(_format_body_value(item) for item in value)
        return f"[{inner}]"

    return str(value)


def format_request(req: Request) -> str:
    """Render a request as a human readable summary."""
    url = req.url
    for param in req.path_params:
        param.route = url
        url = param.highlight()

    url += req._parse_query_params()

    lines = [f"{Fore.LIGHTWHITE_EX}{req.method!s}{Fore.RESET} {url}"]

    if req.description:
        lines.append(f"  {req.description}")

    if req.body_base:
        lines.append("")
        lines.append(f"{Fore.LIGHTBLACK_EX}BODY{Fore.RESET}")
        if isinstance(req.body_base, dict):
            lines.extend(f"  {field}: {_format_body_value(value)}" for field, value in req.body_base.items())
        else:
            lines.append(f"  {_format_body_value(req.body_base)}")

    if req.headers_required:
        lines.append("")
        lines.append(f"{Fore.LIGHTBLACK_EX}HEADERS{Fore.RESET}")
        lines.extend(f"  - {header}" for header in req.headers_required)

    return "\n".join(lines)


def _format_body(body: str) -> str:
    """Pretty print the body when it is JSON, otherwise return it unchanged."""
    try:
        parsed_body = json.loads(body)
    except json.JSONDecodeError:
        return body

    return json.dumps(parsed_body, indent=2, ensure_ascii=False)


def format_response(resp: Response, code_only: bool = False, body_only: bool = False, as_json: bool = False, elapsed: float | None = None) -> str:
    """Render a response for the terminal.

    - code_only: only the status code
    - body_only: only the response body
    - as_json: the status code and the body as a JSON object
    - default: the status line and the body

    JSON bodies are pretty printed with an indent of 2.
    """
    body = resp.text

    if code_only:
        return str(resp.status_code)

    if body_only:
        return _format_body(body)

    if as_json:
        try:
            parsed_body = json.loads(body)
        except json.JSONDecodeError:
            parsed_body = body

        return json.dumps({"code": resp.status_code, "headers": dict(resp.headers), "time": elapsed, "body": parsed_body}, indent=2, ensure_ascii=False)

    headers = "\n".join(f"  {name}: {value}" for name, value in resp.headers.items())
    timing = f"{elapsed:.3f}s" if elapsed is not None else "unknown"
    return f"{resp.status_code} {resp.reason} ({timing})\n\nHEADERS\n{headers}\n\n{_format_body(body)}"
