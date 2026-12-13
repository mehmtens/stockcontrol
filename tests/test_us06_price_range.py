"""US-06: prices must fit the SQLite INTEGER column."""
import pytest

from stockcontrol.validation import FormReader


@pytest.mark.parametrize("value", ["92233720368547758.08", "1e1000000"])
def test_price_overflow_is_a_field_error(value):
    form = FormReader({"price": value})
    assert form.money_kurus("price", "Price") is None
    assert "price" in form.errors


def test_largest_storable_price():
    form = FormReader({"price": "92233720368547758,07"})
    assert form.money_kurus("price", "Price") == 2**63 - 1
    assert not form.errors
