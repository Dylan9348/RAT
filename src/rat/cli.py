import click
from importlib.metadata import PackageNotFoundError, version

from .commands import request
from .commands.init import init

_CONTEXT_SETTINGS = {"help_option_names": ["-h", "--help"]}

try:
    _version = version("rat-api-tester")
except PackageNotFoundError:
    _version = "0+unknown"


@click.group(context_settings=_CONTEXT_SETTINGS)
@click.version_option(version=_version)
def cli():
    """
    RAT: Request API Testing
    """

cli.add_command(init)

cli.add_command(request.new)
cli.add_command(request.edit)
cli.add_command(request.ls)
cli.add_command(request.show)
cli.add_command(request.send)
cli.add_command(request.rm)
