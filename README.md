
# RAT

RAT is a CLI tool for testing HTTP APIs using reusable request templates.

## Requirements

- Python 3.11 or higher

Dependencies (`pyyaml`, `requests`, `colorama`, `click`) are installed automatically.

## Installation

```bash
git clone https://github.com/Dylan9348/RAT
cd RAT
pip install .
```

> Tip: use `pipx install .` to keep RAT isolated from your other Python packages.

## Usage

### Send a one-off request

```bash
rat send -m GET -u https://github.com -e Dylan9348/RAT
```

expected output:

```text
a very large html file lol
```

### Use request templates

Templates are stored in a `.RAT` folder in your current directory.

```bash
# initialize the .RAT folder
rat init

# create a template
rat new github-req -m GET \
    -u https://github.com \
    -e "{user}/{repo}" \
    -d "gets the html of a github page"

# send it
rat send github-req

# or fill in the placeholders
rat send github-req -p user=Dylan9348 -p repo=RAT
```

### Manage templates

```bash
rat ls                # list all templates
rat show github-req   # show a template
rat edit github-req   # edit a template (basic for now)
rat rm github-req     # remove a template
```

### Request body

Currently, the body can only be sent as JSON. You can declare the type of each field:

```bash
rat new body-example --body '{"name": "STR", "age": "INT"}'
```

Valid types:

- `STR`
- `INT`
- `BOOL`
- `FLOAT`
- `DICT`
- `LIST`
- `ANY`

## Contributing

Issues and pull requests are welcome.

## License

[WTFPL](LICENSE)
