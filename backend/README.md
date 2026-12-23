# archstudio

> The core of [arch](https://github.com/bamr87/arch) and its three doors: the HTTP API, the command line and the MCP server.

```bash
pip install "archstudio @ git+https://github.com/bamr87/arch#subdirectory=backend"
archstudio --help
```

`model.py` is the contract. `extract/` writes a model, `views.py`, `checks.py` and `drift.py` answer questions about it, `generate/` turns it into files, and `store.py` keeps it. `app.py`, `cli.py` and `mcp_server.py` only pass requests on. Tests are in `tests/`; `tools/check.sh backend` runs them with the linter.

The package installs the command line without the studio's web files and library pages. For those, use the container or a checkout.
