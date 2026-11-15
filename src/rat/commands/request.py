import json
import sys

import click

from ..core.method import Method
from ..core.requests import Request
from ..helpers.formatting import Logger
from ..sdk.request import RequestManager, format_request


@click.command
@click.option("-n", "--name", type=str, required=True, help="name to save the request under")
@click.option("-e", "--endpoint", type=str, required=True, help="URL of the endpoint to call")
@click.option("-m", "--method", type=str, required=True, help="HTTP method (GET, POST, PUT, PATCH, DELETE...)")
def new(name: str, endpoint: str, method: Method):
    """Create and save a new request."""
    req = Request(name, endpoint, method)
    RequestManager.save(req)


@click.command
@click.option("-r", "--request", "req_name", type=str, required=True, help="name of the request to edit")
@click.option("-n", "--name", "new_name", type=str, help="new name for the request")
@click.option("-e", "--endpoint", "new_endpoint", type=str, help="new endpoint")
@click.option("-m", "--method", "new_method", type=str, help="new HTTP method")
@click.option("-d", "--description", "new_description", type=str, help="new description")
def edit(req_name: str, new_name: str | None, new_endpoint: str | None, new_method: str | None, new_description: str | None):
    """Edit an existing request."""
    req = RequestManager.get(req_name)

    if new_name is not None:
        req.name = new_name

    if new_endpoint is not None:
        req.endpoint = new_endpoint

    if new_method is not None:
        try:
            req.method = Method(new_method)
        except ValueError:
            Logger.error(f"invalid method '{new_method}'")
            sys.exit(1)

    if new_description is not None:
        req.description = new_description

    RequestManager.edit(req_name, req)
    Logger.success(f"request '{req.name}' updated")


@click.command
def ls():
    """List all saved requests."""
    req_list = RequestManager.get_list()

    for i, req_name in enumerate(req_list, start=1):
        print(f"{i}-. {req_name}")


@click.command
@click.option("-r", "--request", "req_name", type=str, required=True, help="name of the request to show")
def show(req_name: str):
    """Show the details of a saved request."""
    req = RequestManager.get(req_name)
    print(format_request(req))


@click.command
@click.option("-r", "--request", "req_name", type=str, required=True, help="name of the request to send")
@click.option("-b", "--body", "str_body", type=str, help="request body as a JSON string")
def send(req_name: str, str_body: str):
    """Send a saved request."""
    req = RequestManager.get(req_name)

    body = json.loads(str_body)

    req.send(body=body, headers={})
