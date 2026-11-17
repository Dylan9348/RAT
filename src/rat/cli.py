import click

from .commands import request
from .commands.init import init


@click.group
@click.version_option(version="0.1.0")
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