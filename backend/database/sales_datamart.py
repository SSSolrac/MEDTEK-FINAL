"""SQLite sales warehouse facts and chart-ready Data Mart aggregates."""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal


SCHEMA = (
    """CREATE TABLE IF NOT EXISTS sales_mart_state (
        state_key TEXT PRIMARY KEY,
        state_value TEXT NOT NULL,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS sales_fact (
        fact_id TEXT PRIMARY KEY,
        source_key TEXT NOT NULL,
        invoice_date TEXT NOT NULL,
        product_id TEXT,
        quantity_base TEXT,
        region TEXT NOT NULL,
        subcategory TEXT NOT NULL,
        forecast_eligible INTEGER NOT NULL CHECK (forecast_eligible IN (0, 1)),
        missing_region INTEGER NOT NULL CHECK (missing_region IN (0, 1)),
        interco INTEGER NOT NULL CHECK (interco IN (0, 1)),
        unclassified_category INTEGER NOT NULL CHECK (unclassified_category IN (0, 1))
    )""",
    """CREATE INDEX IF NOT EXISTS ix_sales_fact_invoice_date
        ON sales_fact(invoice_date)""",
    """CREATE TABLE IF NOT EXISTS sales_mart_sources (
        source_key TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        source_type TEXT NOT NULL,
        sha256 TEXT NOT NULL,
        period_from TEXT,
        period_to TEXT,
        source_record_count INTEGER NOT NULL,
        eligible_record_count INTEGER NOT NULL,
        imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS mart_sales_daily_coverage (
        invoice_date TEXT PRIMARY KEY,
        source_record_count INTEGER NOT NULL CHECK (source_record_count >= 0)
    )""",
    """CREATE TABLE IF NOT EXISTS mart_sales_daily_by_region_category (
        invoice_date TEXT NOT NULL,
        region TEXT NOT NULL,
        subcategory TEXT NOT NULL,
        eligible_units TEXT NOT NULL,
        eligible_record_count INTEGER NOT NULL CHECK (eligible_record_count >= 0),
        missing_region_rows INTEGER NOT NULL CHECK (missing_region_rows >= 0),
        interco_rows INTEGER NOT NULL CHECK (interco_rows >= 0),
        unclassified_category_rows INTEGER NOT NULL CHECK (unclassified_category_rows >= 0),
        PRIMARY KEY (invoice_date, region, subcategory)
    )""",
    """CREATE INDEX IF NOT EXISTS ix_mart_sales_daily_dimensions_date
        ON mart_sales_daily_by_region_category(invoice_date)""",
)


@dataclass(frozen=True)
class FactRow:
    fact_id: str
    source_key: str
    invoice_date: str
    product_id: str | None
    quantity_base: str | None
    region: str
    subcategory: str
    forecast_eligible: int
    missing_region: int
    interco: int
    unclassified_category: int


def ensure_schema(connection):
    for statement in SCHEMA:
        connection.execute(statement)


def _decimal(value):
    return Decimal(value) if value not in (None, "") else Decimal(0)


def _decimal_text(value):
    return format(value, "f")


def normalized_text(value):
    if value is None:
        return None
    result = " ".join(str(value).split())
    return None if result.lower() in {"", "nan", "none", "<na>", "<missing>"} else result


def rebuild_marts(connection):
    """Rebuild the small chart aggregates from warehouse facts using exact decimals."""
    ensure_schema(connection)
    daily = defaultdict(lambda: {
        "units": Decimal(0), "eligible": 0, "source": 0,
        "missing": 0, "interco": 0, "unclassified": 0,
    })
    dimensions = defaultdict(lambda: {
        "units": Decimal(0), "eligible": 0,
        "missing": 0, "interco": 0, "unclassified": 0,
    })
    for row in connection.execute(
        "SELECT invoice_date, region, subcategory, quantity_base, forecast_eligible, "
        "missing_region, interco, unclassified_category FROM sales_fact"
    ):
        day, region, category, quantity, eligible, missing, interco, unclassified = row
        daily[day]["source"] += 1
        if not eligible:
            continue
        quantity = _decimal(quantity)
        daily[day]["units"] += quantity
        daily[day]["eligible"] += 1
        daily[day]["missing"] += missing
        daily[day]["interco"] += interco
        daily[day]["unclassified"] += unclassified
        cell = dimensions[(day, region, category)]
        cell["units"] += quantity
        cell["eligible"] += 1
        cell["missing"] += missing
        cell["interco"] += interco
        cell["unclassified"] += unclassified

    connection.execute("DELETE FROM mart_sales_daily_coverage")
    connection.execute("DELETE FROM mart_sales_daily_by_region_category")
    connection.executemany(
        "INSERT INTO mart_sales_daily_coverage (invoice_date, source_record_count) VALUES (?, ?)",
        [(day, values["source"]) for day, values in sorted(daily.items())],
    )
    connection.executemany(
        """INSERT INTO mart_sales_daily_by_region_category (
            invoice_date, region, subcategory, eligible_units, eligible_record_count,
            missing_region_rows, interco_rows, unclassified_category_rows
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            (day, region, category, _decimal_text(v["units"]), v["eligible"],
             v["missing"], v["interco"], v["unclassified"])
            for (day, region, category), v in sorted(dimensions.items())
        ],
    )


def insert_facts(connection, facts):
    """Insert facts and apply only newly accepted rows to the curated Data Mart."""
    ensure_schema(connection)
    inserted = []
    for fact in facts:
        cursor = connection.execute(
            """INSERT OR IGNORE INTO sales_fact (
                fact_id, source_key, invoice_date, product_id, quantity_base, region,
                subcategory, forecast_eligible, missing_region, interco, unclassified_category
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                fact.fact_id, fact.source_key, fact.invoice_date, fact.product_id,
                fact.quantity_base, fact.region, fact.subcategory, fact.forecast_eligible,
                fact.missing_region, fact.interco, fact.unclassified_category,
            ),
        )
        if cursor.rowcount == 1:
            inserted.append(fact)
    if inserted:
        _apply_fact_rows(connection, inserted)
    return inserted


def _apply_fact_rows(connection, facts):
    """Incrementally update date, region, and category chart aggregates."""
    daily = defaultdict(lambda: {
        "units": Decimal(0), "eligible": 0, "source": 0,
        "missing": 0, "interco": 0, "unclassified": 0,
    })
    dimensions = defaultdict(lambda: {
        "units": Decimal(0), "eligible": 0,
        "missing": 0, "interco": 0, "unclassified": 0,
    })
    for fact in facts:
        day = fact.invoice_date
        daily[day]["source"] += 1
        if fact.forecast_eligible:
            quantity = _decimal(fact.quantity_base)
            for values in (daily[day], dimensions[(day, fact.region, fact.subcategory)]):
                values["units"] += quantity
                values["eligible"] += 1
                values["missing"] += fact.missing_region
                values["interco"] += fact.interco
                values["unclassified"] += fact.unclassified_category

    for day, delta in daily.items():
        # The coverage mart includes ineligible facts too; eligible units stay separate.
        connection.execute(
            """INSERT INTO mart_sales_daily_coverage(invoice_date, source_record_count)
               VALUES (?, ?) ON CONFLICT(invoice_date) DO UPDATE SET
               source_record_count = source_record_count + excluded.source_record_count""",
            (day, delta["source"]),
        )

    for (day, region, category), delta in dimensions.items():
        current = connection.execute(
            """SELECT eligible_units, eligible_record_count, missing_region_rows,
                      interco_rows, unclassified_category_rows
               FROM mart_sales_daily_by_region_category
               WHERE invoice_date = ? AND region = ? AND subcategory = ?""",
            (day, region, category),
        ).fetchone()
        if current:
            values = (
                _decimal_text(_decimal(current[0]) + delta["units"]),
                current[1] + delta["eligible"], current[2] + delta["missing"],
                current[3] + delta["interco"], current[4] + delta["unclassified"],
            )
            connection.execute(
                """UPDATE mart_sales_daily_by_region_category SET eligible_units=?,
                    eligible_record_count=?, missing_region_rows=?, interco_rows=?,
                    unclassified_category_rows=? WHERE invoice_date=? AND region=? AND subcategory=?""",
                (*values, day, region, category),
            )
        else:
            connection.execute(
                """INSERT INTO mart_sales_daily_by_region_category (
                    invoice_date, region, subcategory, eligible_units, eligible_record_count,
                    missing_region_rows, interco_rows, unclassified_category_rows
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (day, region, category, _decimal_text(delta["units"]), delta["eligible"],
                 delta["missing"], delta["interco"], delta["unclassified"]),
            )


def register_source(connection, *, source_key, name, source_type, sha256, period_from,
                    period_to, source_record_count, eligible_record_count):
    connection.execute(
        """INSERT INTO sales_mart_sources (
            source_key, name, source_type, sha256, period_from, period_to,
            source_record_count, eligible_record_count
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(source_key) DO UPDATE SET
            name=excluded.name, source_type=excluded.source_type, sha256=excluded.sha256,
            period_from=excluded.period_from, period_to=excluded.period_to,
            source_record_count=excluded.source_record_count,
            eligible_record_count=excluded.eligible_record_count,
            imported_at=CURRENT_TIMESTAMP""",
        (source_key, name, source_type, sha256, period_from, period_to,
         source_record_count, eligible_record_count),
    )
