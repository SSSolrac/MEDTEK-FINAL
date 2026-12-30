import pytest
from fastapi import FastAPI

from api.product_display import parse_product_display, product_display_for
from ops.build_product_display import display_rows
from api.forecast_context import install_forecast_context


def test_display_preserves_ids_and_conflicts():
    rows = list(display_rows({"A", "B", "C"}, [
        ("A", "  Item   A "), ("A", "Item A"),
        ("B", "One"), ("B", "Two"), ("OTHER", "Ignored"),
    ]))
    assert rows == [
        ("A", "Item A", "Source name"),
        ("B", "", "Conflicting names"),
        ("C", "", "No source name"),
    ]


def test_display_validates_cohort_and_schema():
    raw = b"Product_ID,Display_Name,Name_Status\nA,Item A,Source name\nB,,Conflicting names\n"
    mapping = product_display_for(raw, {"A": [], "B": []})
    assert mapping["A"]["name"] == "Item A"
    assert mapping["B"]["name"] is None
    with pytest.raises(ValueError):
        product_display_for(raw, {"A": []})
    with pytest.raises(ValueError):
        parse_product_display(raw + b"A,Other,Source name\n")
    with pytest.raises(ValueError):
        parse_product_display(b"Product_ID,Display_Name,Name_Status\nA,Invented,No source name\n")
    with pytest.raises(ValueError):
        parse_product_display(b"Product_ID,Display_Name,Name_Status\nA,Incomplete\n")


def test_display_reference_is_scoped_and_validated(monkeypatch):
    from api import forecast_context
    raw = b"Product_ID,Display_Name,Name_Status\nA,Item A,Source name\n"
    calls = []

    def read(token, pin):
        calls.append((token, pin))
        return raw

    monkeypatch.setattr(forecast_context, "private_bytes", read)
    app = FastAPI()
    pin = ("a" * 64, len(raw))
    install_forecast_context(app, hosted=True, unit_pin=("b" * 64, 1), display_pin=pin)
    assert app.state.forecast_product_display("user-token", {"A": []})["A"]["name"] == "Item A"
    assert calls == [("user-token", pin)]
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as error:
        app.state.forecast_product_display("user-token", {"B": []})
    assert error.value.status_code == 503
