import pytest

from heureka_mcp.text import fields, table


def test_table():
    rows = [{"name": "One", "price": 10.5}, {"name": "Two", "price": 20}]

    assert table("Offers", rows) == [
        "",
        "Offers",
        "name\tprice",
        "One\t10.5",
        "Two\t20",
    ]


def test_table_with_keys_in_another_order():
    rows = [{"name": "One", "price": 10.5}, {"price": 20, "name": "Two"}]

    assert table("Offers", rows)[-2:] == ["One\t10.5", "Two\t20"]


def test_table_row_with_a_missing_key():
    with pytest.raises(KeyError, match="price"):
        table("Offers", [{"name": "One", "price": 10.5}, {"name": "Two"}])


def test_table_without_rows():
    assert table("Offers", []) == []


def test_fields():
    values = {"name": "One", "price": None, "in_stock": False, "reviews": 0}

    assert fields(values) == ["name: One", "price:", "in_stock: no", "reviews: 0"]


@pytest.mark.parametrize(
    ("value", "cell"),
    [
        (None, ""),
        (True, "yes"),
        (False, "no"),
        (0, "0"),
        (0.0, "0"),
        (2399.0, "2399"),
        (1234567.5, "1234567.5"),
        (10000000000000001, "10000000000000001"),
        (1e22, "10000000000000000000000"),
    ],
)
def test_value(value, cell):
    assert table("Values", [{"value": value}])[-1] == cell


@pytest.mark.parametrize(
    "separator",
    [" ", "\t", "\n", "\r", "\r\n", "\v", "\f", "\x1c", "\x85", "\u2028", "\u2029"],
)
def test_separator_inside_a_value(separator):
    value = f"One{separator}{separator}two"

    assert table("Values", [{"value": value}])[-1] == "One two"
    assert fields({"value": value}) == ["value: One two"]
