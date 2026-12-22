# House rules

## Modules

- `server.py`: the FastMCP instance and the tools. A tool calls `client`, then `parsing`, then `formatting`, and does nothing else.
- `http.py`: the network layer. It holds nothing that is specific to the site.
- `client.py`: the requests to the site (URLs, parameters, bodies). It returns raw content.
- `parsing.py`: raw content to models, without network access. A changed page or response structure raises `ToolError`.
- `models.py`: Pydantic models and `Literal` types.
- `formatting.py`: models to text.

## Tools

- Name a tool `verb_object`.
- Give every parameter a description.
- Use `Literal` for a closed set of values, and put limits in the schema.
- Say in the docstring what the tool returns and what an empty cell means.
- Set `read_only_hint` and `open_world_hint` explicitly.
- Raise `ToolError` for a predictable failure. The message says what to do next.
- Return compact text with `output_schema=None`: tab-separated rows for a list, `key: value` lines for one object.

## Network

- Send every request through `http.py`. Open sessions with `new_session`, because the fake network of the tests covers only those.
- Call `check_status` before you return content. Handle a status that has its own meaning for the site before that call.
- A URL from a tool argument must be on the domain of the site. Check it before the request, because otherwise the tool can be made to fetch anything.
- Request such a URL with `allow_redirects=False`. Check every redirect target against the domain of the site before you request it.

## Tests

- Tests never touch the network. The fixture in `tests/conftest.py` replaces the session.
- Run them with `uv run pytest`.

## Template

`http.py` and `AGENTS.md` come from the mcp-kit template. Make general improvements there.
