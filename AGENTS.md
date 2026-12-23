# House rules

## Modules

- `server.py`: the FastMCP instance and the tools. A tool calls `client`, then `parsing`, then `formatting`, and does nothing else.
- `http.py`: the network layer. It holds nothing that is specific to the site.
- `client.py`: the requests to the site (URLs, parameters, bodies). It returns raw content.
- `parsing.py`: raw content to models, without network access. A changed page or response structure raises `ToolError`.
- `models.py`: Pydantic models and `Literal` types.
- `formatting.py`: models to text. It picks the fields and builds the summary line.
- `text.py`: the format of a result. It holds nothing that is specific to the site.

## Tools

- Name a tool `verb_object`.
- Give every parameter a description.
- Use `Literal` for a closed set of values, and put limits in the schema.
- Give an optional parameter with a closed set of values or with limits a real default, for example `"any"`, not `None`. `X | None` becomes `anyOf` in the schema, and then the reference page does not show the values and limits. If no real default makes sense, use `None` and write the values and limits in the description.
- Say in the docstring what the tool returns and what an empty cell means.
- Set `read_only_hint` and `open_world_hint` explicitly.
- Raise `ToolError` for a predictable failure. The message says what to do next.
- In `README.md`, give each tool one line, written for people. The reference page is generated from the descriptions and the schema, so put the details there.

## Results

- Return text with `output_schema=None`.
- The first line is a summary: what is shown, how many were found, and what applies to all rows, such as the currency or the page.
- A list is a table: an empty line, a title, a header line with the column names, then one line for each row. Tabs separate the columns.
- One object is `key: value` lines. Tables can follow them.
- Write column names in snake_case. Add the unit when the name alone does not show it, for example `rating_percent`.
- An empty cell means that there is no value or that it is unknown, and the docstring says which. `0` and `no` are real values.
- An empty result is not an error. Return the summary line and one sentence that says that there is nothing. When the page has none of the content that the parser expects, raise `ToolError` instead, because the page probably changed.
- Build tables and `key: value` lines with `table` and `fields` from `text.py`, never by hand. Both return lines. Join them with the summary line using `\n`.

An example with made-up data:

```text
2 of 5 offers, prices in EUR
product: Example kettle
rating_percent: 94

Offers
shop	delivery_days	price
First shop	2	24.9
Second shop		26
```

## Network

- Send every request through `http.py`. Open sessions with `new_session`, because the fake network of the tests covers only those.
- Call `check_status` before you return content. Handle a status that has its own meaning for the site before that call.
- A URL from a tool argument must be on the domain of the site. Check it before the request, because otherwise the tool can be made to fetch anything.
- Request such a URL with `allow_redirects=False`. Check every redirect target against the domain of the site before you request it.

## Tests

- Tests never touch the network. The fixture in `tests/conftest.py` replaces the session.
- Run them with `uv run pytest`.

## Template

These files are generic and come from the mcp-kit template. Make general improvements there.

- `AGENTS.md`, `.github/workflows/docs.yml`, `.github/workflows/tests.yml`, `.gitignore`, `.python-version`
- `__init__.py`, `http.py`, `text.py`
- `tests/conftest.py`, `tests/test_http.py`, `tests/test_text.py`
