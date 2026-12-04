import csv

from api.routes.revised_history import build_revised_history


def test_revised_history_aggregates_years_without_inventing_months(tmp_path):
    source = tmp_path / "scenario.csv"
    with source.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "Scenario_year",
                "Existing_2025_SKU",
                "ISO_week",
                "Eligible_source_base_quantity",
            ],
        )
        writer.writeheader()
        for year in range(2021, 2025):
            writer.writerow(
                {
                    "Scenario_year": year,
                    "Existing_2025_SKU": f"SKU-{year}",
                    "ISO_week": 1,
                    "Eligible_source_base_quantity": "12.5",
                }
            )

    result = build_revised_history(source)

    assert [row["year"] for row in result["years"]] == [2021, 2022, 2023, 2024]
    assert all(row["quantity"] == 12.5 for row in result["years"])
    assert all(row["week_count"] == 1 for row in result["years"])
    assert result["years"][0]["evidence_status"] == "MODELED_SCENARIO_NOT_OBSERVED_HISTORY"
    assert "monthly" in result["limitations"][1]


def test_revised_history_rejects_missing_scenario_year(tmp_path):
    source = tmp_path / "scenario.csv"
    source.write_text(
        "Scenario_year,Existing_2025_SKU,ISO_week,Eligible_source_base_quantity\n"
        "2021,SKU-1,1,10\n",
        encoding="utf-8",
    )

    try:
        build_revised_history(source)
    except ValueError as exc:
        assert "2021 through 2024" in str(exc)
    else:
        raise AssertionError("Missing scenario years must not be presented as complete history.")


def test_revised_history_fails_closed_when_pinned_integrity_does_not_match(tmp_path):
    from api.routes import revised_history
    from fastapi.testclient import TestClient
    from fastapi import FastAPI

    source = tmp_path / "Sales_SKU_Week_Scenarios.csv"
    source.write_text(
        "Scenario_year,Existing_2025_SKU,ISO_week,Eligible_source_base_quantity\n"
        "2021,SKU-1,1,10\n2022,SKU-1,1,10\n2023,SKU-1,1,10\n2024,SKU-1,1,10\n",
        encoding="utf-8",
    )
    app = FastAPI()
    app.include_router(revised_history.router)
    old_source = revised_history.SOURCE_FILE
    revised_history.SOURCE_FILE = source
    try:
        response = TestClient(app).get("/api/analytics/revised-scenario")
    finally:
        revised_history.SOURCE_FILE = old_source
    assert response.status_code == 503
    assert "integrity" in response.json()["detail"].lower()


def test_revised_history_accepts_exact_pinned_source_digest(tmp_path):
    import hashlib
    from api.routes.revised_history import build_revised_history

    source = tmp_path / "Sales_SKU_Week_Scenarios.csv"
    source.write_text(
        "Scenario_year,Existing_2025_SKU,ISO_week,Eligible_source_base_quantity\n"
        "2021,SKU-1,1,10\n2022,SKU-1,1,10\n2023,SKU-1,1,10\n2024,SKU-1,1,10\n",
        encoding="utf-8",
    )
    data = source.read_bytes()
    result = build_revised_history(
        source, expected_size=len(data), expected_sha256=hashlib.sha256(data).hexdigest()
    )
    assert len(result["years"]) == 4


def test_revised_history_aggregate_cache_is_content_keyed_and_returns_copies():
    import hashlib
    from api.routes.revised_history import build_revised_history_from_bytes

    def payload_for(quantity):
        lines = [
            "Scenario_year,Existing_2025_SKU,ISO_week,Eligible_source_base_quantity"
        ]
        lines.extend(
            f"{year},SKU-{year},1,{quantity}" for year in range(2021, 2025)
        )
        return ("\n".join(lines) + "\n").encode("utf-8")

    first_payload = payload_for(10)
    first_digest = hashlib.sha256(first_payload).hexdigest()
    first = build_revised_history_from_bytes(
        first_payload,
        source_name="Sales_SKU_Week_Scenarios.csv",
        expected_size=len(first_payload),
        expected_sha256=first_digest,
    )
    first["years"][0]["quantity"] = -1

    cached = build_revised_history_from_bytes(
        first_payload,
        source_name="Sales_SKU_Week_Scenarios.csv",
        expected_size=len(first_payload),
        expected_sha256=first_digest,
    )
    assert cached is not first
    assert cached["years"][0]["quantity"] == 10

    second_payload = payload_for(11)
    second_digest = hashlib.sha256(second_payload).hexdigest()
    updated = build_revised_history_from_bytes(
        second_payload,
        source_name="Sales_SKU_Week_Scenarios.csv",
        expected_size=len(second_payload),
        expected_sha256=second_digest,
    )
    assert updated["years"][0]["quantity"] == 11
