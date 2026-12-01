import json
import sys
import time
from typing import Any

import click

from ..core.method import Method
from ..core.query_param import QueryParam
from ..core.request_body import BodyFieldType, parse, verify
from ..core.requests import Request
from ..helpers.clipboard import copy_to_clipboard
from ..helpers.formatting import Logger
from ..sdk.request import RequestManager, format_request, format_response

_CONTEXT_SETTINGS = {"help_option_names": ["-h", "--help"]}


def _parse_body(str_body: str | None) -> Any:
    """Turn the --body JSON string into a python value of any JSON type."""
    if str_body is None:
        return None

    try:
        return json.loads(str_body)
    except json.JSONDecodeError as error:
        Logger.error(f"invalid body, it must be a JSON string ({error})")
        sys.exit(1)


def _parse_headers(raw_headers: tuple[str, ...]) -> dict[str, str]:
    """Turn the --header "name=value" strings into a headers dict."""
    headers: dict[str, str] = {}

    for raw_header in raw_headers:
        if "=" not in raw_header:
            Logger.error(f"invalid header \"{raw_header}\", it must look like name=value")
            sys.exit(1)

        name, value = raw_header.split("=", 1)
        name = name.strip()

        if not name:
            Logger.error(f"invalid header \"{raw_header}\", the name cannot be empty")
            sys.exit(1)

        headers[name] = value.strip()

    return headers


def _parse_required_headers(raw_headers: tuple[str, ...]) -> list[str]:
    """Turn the --header strings into the request's saved header list.

    A header may be stored as `name=value` or as a bare `name`. A bare name
    is a required header whose value is asked for when the request is sent.
    """
    headers: list[str] = []

    for raw_header in raw_headers:
        if "=" in raw_header:
            name, value = raw_header.split("=", 1)
            name = name.strip()

            if not name:
                Logger.error(f"invalid header \"{raw_header}\", the name cannot be empty")
                sys.exit(1)

            headers.append(f"{name}={value.strip()}")
            continue

        name = raw_header.strip()

        if not name:
            Logger.error("invalid header, the name cannot be empty")
            sys.exit(1)

        headers.append(name)

    return headers


def _merge_required_headers(req: Request, provided: dict[str, str]) -> dict[str, str]:
    """Merge saved headers with the ones provided on the command line.

    Command line headers win. Saved headers without a value are asked for,
    just like missing path parameters and body fields.
    """
    headers = dict(provided)
    # Header names are case-insensitive, so a command line header replaces a
    # saved one even when the casing differs.
    provided_names = {name.lower() for name in headers}

    for raw_header in req.headers_required:
        if "=" in raw_header:
            name, value = raw_header.split("=", 1)
            name = name.strip()
            value = value.strip()
        else:
            name = raw_header.strip()
            value = None

        if not name or name.lower() in provided_names:
            continue

        if value is None:
            value = click.prompt(name, default="", show_default=False)

        headers[name] = value

    return headers


def _parse_path_params(raw_path_params: tuple[str, ...]) -> dict[str, str]:
    """Turn the --path-param "name=value" strings into a dict."""
    path_params: dict[str, str] = {}

    for raw_param in raw_path_params:
        if "=" not in raw_param:
            Logger.error(f"invalid path parameter \"{raw_param}\", it must look like name=value")
            sys.exit(1)

        name, value = raw_param.split("=", 1)
        path_params[name.strip()] = value.strip()

    return path_params


def _parse_query_params(
    raw_query_params: tuple[str, ...],
    optional_query_params: tuple[str, ...],
) -> list[QueryParam]:
    """Turn the --query-param and --optional-query-param strings into QueryParam objects.

    A required parameter is stored as `name` (its value is asked for when the
    request is sent) or as `name=value` (the value is already known). An
    optional parameter is stored as a bare name and is only included when the
    user accepts it when sending.
    """
    query_params: list[QueryParam] = []

    for raw_param in raw_query_params:
        if "=" in raw_param:
            name, value = raw_param.split("=", 1)
            name = name.strip()
            value = value.strip()
        else:
            name = raw_param.strip()
            value = None

        if not name:
            Logger.error(f"invalid query parameter \"{raw_param}\", the name cannot be empty")
            sys.exit(1)

        query_params.append(QueryParam(name=name, value=value, required=True))

    for raw_name in optional_query_params:
        name = raw_name.strip()

        if not name or "=" in name:
            Logger.error(f"invalid optional query parameter \"{raw_name}\", it must be only a name")
            sys.exit(1)

        query_params.append(QueryParam(name=name, value=None, required=False))

    return query_params


def _fill_path_params(req: Request, provided: dict[str, str]) -> str:
    """Ask for missing values in route order, previewing the route as it fills."""
    route = req.endpoint

    for param in req.path_params:
        param.route = route

        if param.name not in provided:
            provided[param.name] = click.prompt(param.highlight())
            Logger.clear_line()

        route = param.fill(provided[param.name])

    return route


def _resolve_query_params(req: Request) -> None:
    """Fill the values of the query parameters before sending.

    Required parameters always ask for a value when none is stored. Optional
    parameters first ask whether to use them and then, if accepted, ask for a
    value when none is stored.
    """
    for param in req.query_params:
        if param.required:
            if param.value is None:
                param.value = click.prompt(param.name, default="", show_default=False)

            continue

        if not click.confirm(f'do you wanna use the query parameter "{param.name}"?', default=False):
            param.value = None
            continue

        if param.value is None:
            param.value = click.prompt(param.name, default="", show_default=False)


def _marker_of(example: Any) -> BodyFieldType:
    """Normalize a stored body marker (enum or plain string) to BodyFieldType."""
    if isinstance(example, BodyFieldType):
        return example

    try:
        return BodyFieldType(str(example).upper())
    except ValueError:
        return BodyFieldType.ANY


def _to_markers(example: Any) -> Any:
    """Turn a stored body example into real BodyFieldType markers.

    RequestStorage keeps the markers as plain strings, so a loaded
    body_base holds strings like "INT" instead of BodyFieldType members.
    """
    if isinstance(example, dict):
        return {key: _to_markers(value) for key, value in example.items()}

    if isinstance(example, list):
        return [_to_markers(item) for item in example]

    return _marker_of(example)


def _json_value(text: str) -> Any:
    return json.loads(text)


def _prompt_value(name: str, example: Any) -> Any:
    """Ask the user for the value of one body field, guided by its example type."""
    if isinstance(example, dict):
        return {key: _prompt_value(key, sub_example) for key, sub_example in example.items()}

    if isinstance(example, list):
        return [_prompt_value(f"{name}[{index}]", sub_example) for index, sub_example in enumerate(example)]

    if example is BodyFieldType.INT:
        return click.prompt(f"{name} ({example.value})", type=int)

    if example is BodyFieldType.FLOAT:
        return click.prompt(f"{name} ({example.value})", type=float)

    if example is BodyFieldType.BOOL:
        return click.prompt(f"{name} ({example.value})", type=bool)

    if example is BodyFieldType.STRING:
        return click.prompt(f"{name} ({example.value})")

    # LIST, DICT and ANY accept any JSON value.
    return click.prompt(f"{name} ({example.value} as JSON)", type=click.types.FuncParamType(_json_value))


def _prompt_body(body_example: Any) -> Any:
    """Ask the user for a value for every field expected by the request's body."""
    example = _to_markers(body_example)
    body = _prompt_value("body", example)

    if not verify(body, example):
        Logger.error("the body doesn't match the fields expected by the request")
        sys.exit(1)

    return body


@click.command(context_settings=_CONTEXT_SETTINGS)
@click.argument("name", type=str, required=True, metavar="<REQUEST-NAME>")
@click.option("-e", "--endpoint", type=str, default="/", show_default=True, help="endpoint to call, it is appended to the base URL")
@click.option("-u", "--base-url", "base_url", type=str, required=True, help="base URL of the API")
@click.option("-d", "--description", type=str, help="describe the request")
@click.option("-m", "--method", type=str, required=True, help="HTTP method (GET, POST, PUT, PATCH, DELETE...)")
@click.option("-b", "--body", "str_body", type=str, help="example body as a JSON string of any type, it defines the expected fields")
@click.option("-H", "--header", "raw_headers", type=str, multiple=True, help="header as name=value or name, repeat it for more headers")
@click.option("-Q", "--query-param", "raw_query_params", type=str, multiple=True, metavar="<NAME[=VALUE]>", help="required query parameter as name or name=value, repeat it for more parameters")
@click.option("-O", "--optional-query-param", "optional_query_params", type=str, multiple=True, metavar="<NAME>", help="optional query parameter name, repeat it for more parameters")
def new(
    name: str,
    endpoint: str,
    base_url: str,
    description: str,
    method: Method,
    str_body: str | None,
    raw_headers: tuple[str, ...],
    raw_query_params: tuple[str, ...],
    optional_query_params: tuple[str, ...],
):
    """Create and save a new request."""
    body = _parse_body(str_body)

    # The saved body holds the type of every field, not the example values.
    # An explicit JSON null is a valid body (parsed as ANY), so the guard
    # checks the CLI option instead of the parsed value.
    body_base = parse(body) if str_body is not None else {}
    headers_required = _parse_required_headers(raw_headers)
    query_params = _parse_query_params(raw_query_params, optional_query_params)

    try:
        method = Method(method.upper())
        req = Request(
            name,
            method,
            base_url,
            endpoint,
            description,
            body_base=body_base,
            headers_required=headers_required,
            query_params=query_params,
        )
    except ValueError as error:
        Logger.error(str(error))
        sys.exit(1)

    RequestManager.save(req)


@click.command(context_settings=_CONTEXT_SETTINGS)
@click.argument("request", type=str, required=True, metavar="<REQUEST>")
@click.option("-f", "--force", is_flag=True, help="remove without asking for confirmation")
def rm(request: str, force: bool):
    """Remove a Request"""

    exists = RequestManager.exists(request)
    
    if not exists:
        Logger.error("the request doesn't exists")
        sys.exit(1)

    if not force and not click.confirm(f'remove request "{request}"?', default=False):
        return

    RequestManager.remove(request)

    Logger.ok("removed")


@click.command(context_settings=_CONTEXT_SETTINGS)
@click.argument("req_name", type=str, required=True, metavar="<REQUEST>")
@click.option("-n", "--name", "new_name", type=str, help="new name for the request")
@click.option("-e", "--endpoint", "new_endpoint", type=str, help="new endpoint")
@click.option("-u", "--base-url", "new_base_url", type=str, help="new base URL")
@click.option("-m", "--method", "new_method", type=str, help="new HTTP method")
@click.option("-d", "--description", "new_description", type=str, help="new description")
@click.option("-H", "--header", "raw_headers", type=str, multiple=True, help="replace headers with name=value or name, repeat it for more headers")
@click.option("-b", "--body", "str_body", type=str, help="replace the body example with a JSON string")
@click.option("-Q", "--query-param", "raw_query_params", type=str, multiple=True, metavar="<NAME[=VALUE]>", help="replace query params with required names or name=value pairs, repeat it for more parameters")
@click.option("-O", "--optional-query-param", "optional_query_params", type=str, multiple=True, metavar="<NAME>", help="replace query params with optional names, repeat it for more parameters")
def edit(
    req_name: str,
    new_name: str | None,
    new_endpoint: str | None,
    new_base_url: str | None,
    new_method: str | None,
    new_description: str | None,
    raw_headers: tuple[str, ...],
    str_body: str | None,
    raw_query_params: tuple[str, ...],
    optional_query_params: tuple[str, ...],
):
    """Edit an existing request."""
    req = RequestManager.get(req_name)

    if new_name is not None:
        req.name = new_name

    if new_endpoint is not None:
        try:
            req.endpoint = new_endpoint
        except ValueError as error:
            Logger.error(str(error))
            sys.exit(1)

    if new_base_url is not None:
        req.base_url = new_base_url

    if new_method is not None:
        try:
            req.method = Method(new_method)
        except ValueError:
            Logger.error(f"invalid method \"{new_method}\"")
            sys.exit(1)

    if new_description is not None:
        req.description = new_description

    if str_body is not None:
        req.body_base = parse(_parse_body(str_body))

    if raw_headers:
        req.headers_required = _parse_required_headers(raw_headers)

    if raw_query_params or optional_query_params:
        req.query_params = _parse_query_params(raw_query_params, optional_query_params)

    RequestManager.edit(req_name, req)
    Logger.ok(f"request \"{req.name}\" updated")


@click.command(context_settings=_CONTEXT_SETTINGS)
def ls():
    """List all saved requests."""
    req_list = RequestManager.get_list()

    for i, req_name in enumerate(req_list, start=1):
        print(f"{i}-. {req_name}")


@click.command(context_settings=_CONTEXT_SETTINGS)
@click.argument("req_name", type=str, required=True, metavar="<REQUEST>")
def show(req_name: str):
    """Show the details of a saved request."""
    req = RequestManager.get(req_name)
    print(format_request(req))


@click.command(context_settings=_CONTEXT_SETTINGS)
@click.argument("req_name", type=str, required=False, metavar="[<REQUEST>]")
@click.option("-e", "--endpoint", type=str, help="endpoint to call, it is appended to the base URL")
@click.option("-m", "--method", type=str, help="HTTP method (GET, POST, PUT, PATCH, DELETE...)")
@click.option("-b", "--body", "str_body", type=str, help="request body as a JSON string")
@click.option("-H", "--header", "raw_headers", type=str, multiple=True, help="extra header as name=value, repeat it for more headers")
@click.option("-p", "--path-param", "raw_path_params", type=str, multiple=True, help="path parameter as name=value, repeat it for more parameters")
@click.option("-Q", "--query-param", "raw_query_params", type=str, multiple=True, metavar="<NAME[=VALUE]>", help="required query parameter for this call")
@click.option("-O", "--optional-query-param", "optional_query_params", type=str, multiple=True, metavar="<NAME>", help="optional query parameter for this call")
@click.option("-u", "--base-url", "base_url", type=str, help="base URL of the API, required when no saved request is given")
@click.option("-q", "--quiet", "--silent", "quiet", is_flag=True, help="do not print the response output")
@click.option("-j", "--json", "as_json", is_flag=True, help="print the status code and the body as JSON")
@click.option("-c", "--copy", "copy_output", is_flag=True, help="copy the output to the clipboard")
@click.option("-C", "--code-only", "code_only", is_flag=True, help="print only the status code")
@click.option("-B", "--body-only", "body_only", is_flag=True, help="print only the response body")
def send(req_name: str | None, endpoint: str | None, method: str | None, str_body: str | None, raw_headers: tuple[str, ...], raw_path_params: tuple[str, ...], raw_query_params: tuple[str, ...], optional_query_params: tuple[str, ...], base_url: str | None, quiet: bool, as_json: bool, copy_output: bool, code_only: bool, body_only: bool):
    """Send a saved request, or an ad-hoc one with --base-url and --method."""
    if req_name is not None:
        req = RequestManager.get(req_name)

        if method is not None:
            try:
                req.method = Method(method.upper())
            except ValueError:
                Logger.error(f"invalid method \"{method}\"")
                sys.exit(1)

        if endpoint is not None:
            try:
                req.endpoint = endpoint
            except ValueError as error:
                Logger.error(str(error))
                sys.exit(1)
    else:
        if base_url is None:
            Logger.error("a base URL is required when no saved request is given, use -u/--base-url")
            sys.exit(1)

        if method is None:
            Logger.error("a method is required when no saved request is given, use -m/--method")
            sys.exit(1)

        try:
            req = Request(
                name="send",
                method=Method(method.upper()),
                base_url=base_url,
                endpoint=endpoint or "/",
            )
        except ValueError as error:
            Logger.error(str(error))
            sys.exit(1)

    body = _parse_body(str_body)
    if str_body is not None and req.body_base and not verify(body, _to_markers(req.body_base)):
        Logger.error("the body doesn't match the fields expected by the request")
        sys.exit(1)
    if raw_query_params or optional_query_params:
        overrides = _parse_query_params(raw_query_params, optional_query_params)
        names = {item.name for item in overrides}
        req.query_params = [item for item in req.query_params if item.name not in names] + overrides
    headers = _parse_headers(raw_headers)
    path_params = _parse_path_params(raw_path_params)

    # Missing path parameters are asked for, just like missing body fields.
    try:
        req.endpoint = _fill_path_params(req, path_params)
    except ValueError as error:
        Logger.error(str(error))
        sys.exit(1)

    _resolve_query_params(req)
    headers = _merge_required_headers(req, headers)

    # Without a body on the command line, a request that defines a body
    # asks the user for a value for every expected field.
    if str_body is None and req.body_base:
        body = _prompt_body(req.body_base)

    started = time.perf_counter()
    resp = RequestManager.send(req, base_url=base_url, body=body, headers=headers)
    elapsed = time.perf_counter() - started
    output = format_response(resp, code_only=code_only, body_only=body_only, as_json=as_json, elapsed=elapsed)

    if copy_output:
        copied = copy_to_clipboard(output)

        if copied and not quiet:
            Logger.log("output copied to the clipboard")

        if not copied:
            Logger.warn("could not copy the output to the clipboard")

    if not quiet:
        Logger.raw(output)
