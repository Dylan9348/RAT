import click

from .commands.init import init

@click.group
def cli():
    """
    RAT CLI
    Request Api Tester
    """

cli.add_command(init)
