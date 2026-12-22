from collections.abc import Mapping, Sequence

Cell = str | float | None


def table(title: str, rows: Sequence[Mapping[str, Cell]]) -> list[str]:
    """Return the lines of a titled table, or no lines when there are no rows.

    The keys of the first row are the column names.
    """
    if not rows:
        return []
    columns = list(rows[0])
    lines = ["\t".join(_cell(row[column]) for column in columns) for row in rows]
    return ["", title, "\t".join(columns), *lines]


def fields(values: Mapping[str, Cell]) -> list[str]:
    """Return one `key: value` line for each value of one object."""
    # rstrip() removes the space after the colon of an unknown value.
    return [f"{key}: {_cell(value)}".rstrip() for key, value in values.items()]


def _cell(value: Cell) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    # split() also removes tabs and line breaks, which would otherwise break the format.
    return " ".join(str(value).split())
