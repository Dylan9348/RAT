import sys

from ..helpers import directory

def start_context():
    global RAT_DIRECTORY
    rat_dir = directory.find(".RAT")

    if rat_dir is None:
        sys.exit(1)

    RAT_DIRECTORY = rat_dir