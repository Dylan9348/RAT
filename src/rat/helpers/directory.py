from pathlib import Path


def find(dir_name: str) -> Path | None:
    current = Path.cwd()

    while True:
        directory = current / dir_name

        if directory.is_dir():
            return directory

        if current.parent == current:
            return None

        current = current.parent


def mkdirs(parent: Path, childrens: list[str]):
    for child in childrens:
        (parent / child).mkdir(parents= True, exist_ok= True)