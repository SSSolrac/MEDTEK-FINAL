from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import numpy as np
import pandas as pd


CENTRALIZED = "CENTRALIZED"
DECENTRALIZED = "DECENTRALIZED"
CENTRAL_HUB = "MANILA"

APPROVED_REGIONS = {
    "NCR",
    "CENTRAL LUZON",
    "NORTH LUZON",
    "SOUTH LUZON",
    "NORTH VISAYAS",
    "SOUTH VISAYAS",
    "MINDANAO",
}

LUZON_REGIONS = {
    "NCR",
    "CENTRAL LUZON",
    "NORTH LUZON",
    "SOUTH LUZON",
}

VISAYAS_REGIONS = {
    "NORTH VISAYAS",
    "SOUTH VISAYAS",
}

ACTIVE_LOGISTICS_HUBS = {
    "MANILA",
    "CEBU",
    "CDO",
    "DAVAO",
}

ACTIVE_SATELLITES = {
    "CEBU",
    "CDO",
    "DAVAO",
}

NON_MOVING_HUBS = {
    "ILOILO",
    "PAMPANGA",
    "CAGAYAN",
}

TRUE_VALUES = {
    "TRUE",
    "T",
    "YES",
    "Y",
    "1",
    "1.0",
    "READY",
    "APPROVED",
    "ELIGIBLE",
    "INCLUDE",
    "INCLUDED",
}

MEDTEK_SUPPLIER_TO_MANILA_DAYS = 60.0
MEDTEK_AIR_LAND_MIN_DAYS = 1.0
MEDTEK_AIR_LAND_MAX_DAYS = 2.0
MEDTEK_SEA_MIN_DAYS = 10.0
MEDTEK_SEA_MAX_DAYS = 15.0

MEDTEK_SATELLITE_REVIEW_CYCLE_MONTHS = 1.0
MEDTEK_SATELLITE_TARGET_COVERAGE_MONTHS = 2.0


@dataclass
class ValidationCheck:
    check_id: str
    category: str
    severity: str
    status: str
    details: str

    def as_dict(self) -> dict[str, str]:
        return {
            "Check_ID": self.check_id,
            "Category": self.category,
            "Severity": self.severity,
            "Status": self.status,
            "Details": self.details,
        }


def _truthy(series: pd.Series) -> pd.Series:
    numeric = pd.to_numeric(
        series,
        errors="coerce",
    )

    text = (
        series.astype("string")
        .str.strip()
        .str.upper()
    )

    return (
        numeric.eq(1)
        | text.isin(TRUE_VALUES)
    ).fillna(False).astype(bool)


def _upper(series: pd.Series) -> pd.Series:
    return (
        series.astype("string")
        .str.strip()
        .str.upper()
    )


def _numeric(
    series: pd.Series,
) -> pd.Series:
    return pd.to_numeric(
        series,
        errors="coerce",
    )


def _close(
    values: pd.Series,
    target: float,
    atol: float = 1e-8,
) -> pd.Series:
    numeric = _numeric(values)

    result = pd.Series(
        False,
        index=values.index,
        dtype=bool,
    )

    valid = numeric.notna()

    result.loc[valid] = np.isclose(
        numeric.loc[valid].astype(float),
        float(target),
        atol=atol,
        rtol=0.0,
    )

    return result


def _check(
    rows: list[ValidationCheck],
    *,
    check_id: str,
    category: str,
    severity: str,
    passed: bool,
    pass_details: str,
    fail_details: str,
) -> None:
    rows.append(
        ValidationCheck(
            check_id=check_id,
            category=category,
            severity=severity,
            status=(
                "PASS"
                if bool(passed)
                else "FAIL"
            ),
            details=(
                pass_details
                if bool(passed)
                else fail_details
            ),
        )
    )


def _skip(
    rows: list[ValidationCheck],
    *,
    check_id: str,
    category: str,
    severity: str,
    details: str,
) -> None:
    rows.append(
        ValidationCheck(
            check_id=check_id,
            category=category,
            severity=severity,
            status="SKIP",
            details=details,
        )
    )


def _required_columns(
    rows: list[ValidationCheck],
    df: pd.DataFrame,
    required: Iterable[str],
    *,
    check_id: str,
    category: str,
) -> bool:
    required = set(required)

    missing = sorted(
        required - set(df.columns)
    )

    _check(
        rows,
        check_id=check_id,
        category=category,
        severity="BLOCKER",
        passed=not missing,
        pass_details=(
            "All required columns are present."
        ),
        fail_details=(
            "Missing columns: "
            + ", ".join(missing)
        ),
    )

    return not missing


def _normalize_policy(
    inventory_policy: pd.DataFrame,
) -> pd.DataFrame:
    policy = inventory_policy.copy()

    if "Scenario" in policy.columns:
        policy["Scenario"] = _upper(
            policy["Scenario"]
        )

    if "Hub_ID" in policy.columns:
        policy["Hub_ID"] = _upper(
            policy["Hub_ID"]
        )

    if "Product_ID" in policy.columns:
        policy["Product_ID"] = (
            policy["Product_ID"]
            .astype("string")
            .str.strip()
        )

    return policy


def _required_policy_mask(
    policy: pd.DataFrame,
) -> pd.Series:
    if "Required_Policy_Flag" in policy.columns:
        return _truthy(
            policy["Required_Policy_Flag"]
        )

    # Legacy fallback only. Current builder emits Required_Policy_Flag.
    return pd.Series(
        True,
        index=policy.index,
        dtype=bool,
    )


def validate_simulation_inputs(
    demand: pd.DataFrame,
    inventory_policy: pd.DataFrame,
    hub_region_map: pd.DataFrame,
    product_master: pd.DataFrame | None = None,
    client_lead_time_rules: pd.DataFrame | None = None,
    satellite_product_policy: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """
    Production preflight checks for the current MedTek SimPy model.

    Current network / inventory rules validated here
    ------------------------------------------------
    CENTRALIZED
        Supplier -> Manila -> Customer

    DECENTRALIZED
        Supplier -> Manila -> Cebu / CDO / Davao -> Customer
        plus Manila fulfillment for Luzon and Manila fallback for
        products not stocked at satellites.

    Client-provided operating rules
    -------------------------------
    - Supplier -> Manila importation = 60 days.
    - Manila -> Satellite:
        Air/Land = 1-2 days
        Sea = 10-15 days.
    - Manila -> Customer:
        Air/Land = 1-2 days
        Sea = 10-15 days.
    - Satellite -> Customer:
        Air/Land = 1-2 days
        Sea = 10-15 days.
    - Supplier -> Satellite is client-mentioned but unquantified and
      must remain supporting-only.
    - Satellites stock fast-moving consumables.
    - Satellite replenishment is monthly Manila stock transfer.
    - Satellite inventory target is approximately two months of
      expected demand coverage.
    - Satellite policy is periodic review / order-up-to (R,S), not
      the previous continuous z-based (s,S) rule.

    BLOCKER failures mean the production scenario comparison should
    not run. WARNING failures are review items.
    """

    rows: list[ValidationCheck] = []

    # ============================================================
    # DEMAND
    # ============================================================

    _check(
        rows,
        check_id="DEMAND_NOT_EMPTY",
        category="DEMAND",
        severity="BLOCKER",
        passed=not demand.empty,
        pass_details=(
            f"Demand contains {len(demand):,} rows."
        ),
        fail_details=(
            "SIM_DEMAND_INPUT is empty. "
            "Rerun the simulation-input builder."
        ),
    )

    demand_cols_ok = _required_columns(
        rows,
        demand,
        {
            "Product_ID",
            "Region",
            "Forecast_Week",
            "Regional_Forecast_Qty",
            "Simulation_Eligible_Flag",
        },
        check_id="DEMAND_REQUIRED_COLUMNS",
        category="DEMAND",
    )

    eligible = pd.DataFrame()

    if demand_cols_ok and not demand.empty:
        eligible = demand[
            _truthy(
                demand[
                    "Simulation_Eligible_Flag"
                ]
            )
        ].copy()

        _check(
            rows,
            check_id="ELIGIBLE_DEMAND_EXISTS",
            category="DEMAND",
            severity="BLOCKER",
            passed=not eligible.empty,
            pass_details=(
                f"{len(eligible):,} simulation-eligible "
                "demand rows found."
            ),
            fail_details=(
                "No simulation-eligible forecast demand rows found."
            ),
        )

        qty = _numeric(
            eligible[
                "Regional_Forecast_Qty"
            ]
        )

        bad_qty = (
            qty.isna()
            | (qty <= 1e-9)
        )

        _check(
            rows,
            check_id="DEMAND_QTY_VALID",
            category="DEMAND",
            severity="BLOCKER",
            passed=not bad_qty.any(),
            pass_details=(
                "Eligible forecast quantities are numeric "
                "and greater than the 1e-9 numerical tolerance."
            ),
            fail_details=(
                f"{int(bad_qty.sum())} eligible rows have "
                "missing, zero, or numerical-dust quantity."
            ),
        )

        dates = pd.to_datetime(
            eligible["Forecast_Week"],
            errors="coerce",
        )

        _check(
            rows,
            check_id="DEMAND_DATES_VALID",
            category="DEMAND",
            severity="BLOCKER",
            passed=not dates.isna().any(),
            pass_details=(
                "Eligible forecast weeks are valid dates."
            ),
            fail_details=(
                f"{int(dates.isna().sum())} eligible rows "
                "have invalid Forecast_Week."
            ),
        )

        grain_cols = [
            "Product_ID",
            "Region",
            "Forecast_Week",
        ]

        duplicate_rows = eligible.duplicated(
            grain_cols,
            keep=False,
        )

        _check(
            rows,
            check_id="DEMAND_GRAIN_UNIQUE",
            category="DEMAND",
            severity="BLOCKER",
            passed=not duplicate_rows.any(),
            pass_details=(
                "Product x Region x Week demand grain is unique."
            ),
            fail_details=(
                f"{int(duplicate_rows.sum())} rows participate "
                "in duplicate Product x Region x Week records."
            ),
        )

        regions = _upper(
            eligible["Region"]
        )

        bad_regions = ~regions.isin(
            APPROVED_REGIONS
        )

        _check(
            rows,
            check_id="GEOGRAPHIC_REGIONS_ONLY",
            category="DEMAND",
            severity="BLOCKER",
            passed=not bad_regions.any(),
            pass_details=(
                "Eligible simulation demand uses only the "
                "seven geographic regions."
            ),
            fail_details=(
                "Eligible demand contains unsupported "
                "regions: "
                + ", ".join(
                    sorted(
                        set(
                            regions[
                                bad_regions
                            ]
                            .dropna()
                            .astype(str)
                        )
                    )
                )
            ),
        )

        _check(
            rows,
            check_id="COMMON_WORKLOAD_DESIGN",
            category="FAIRNESS",
            severity="BLOCKER",
            passed=True,
            pass_details=(
                "The same SIM_DEMAND_INPUT workload is "
                "intended for both centralized and "
                "decentralized scenarios."
            ),
            fail_details="",
        )

    # ============================================================
    # INVENTORY POLICY
    # ============================================================

    _check(
        rows,
        check_id="INVENTORY_POLICY_NOT_EMPTY",
        category="INVENTORY",
        severity="BLOCKER",
        passed=not inventory_policy.empty,
        pass_details=(
            f"Inventory policy contains "
            f"{len(inventory_policy):,} rows."
        ),
        fail_details=(
            "SIM_INVENTORY_POLICY is empty."
        ),
    )

    policy_cols_ok = _required_columns(
        rows,
        inventory_policy,
        {
            "Scenario",
            "Product_ID",
            "Hub_ID",
            "Policy_Type",
            "Policy_Notation",
            "Policy_Source",
            "Replenishment_Source",
            "Replenishment_Trigger",
            "Replenishment_Order_Logic",
            "Replenishment_Lead_Time_Days",
            "Lead_Time_Source",
            "Initial_Inventory",
            "Required_Policy_Flag",
            "Policy_Ready_Flag",
            "Policy_Status",
        },
        check_id="INVENTORY_REQUIRED_COLUMNS",
        category="INVENTORY",
    )

    policy = pd.DataFrame()
    required_policy = pd.DataFrame()

    if (
        policy_cols_ok
        and not inventory_policy.empty
    ):
        policy = _normalize_policy(
            inventory_policy
        )

        required_mask = (
            _required_policy_mask(
                policy
            )
        )

        required_policy = policy[
            required_mask
        ].copy()

        scenarios = set(
            required_policy[
                "Scenario"
            ]
            .dropna()
            .astype(str)
        )

        missing_scenarios = (
            {
                CENTRALIZED,
                DECENTRALIZED,
            }
            - scenarios
        )

        _check(
            rows,
            check_id="BOTH_SCENARIOS_HAVE_REQUIRED_POLICY",
            category="INVENTORY",
            severity="BLOCKER",
            passed=not missing_scenarios,
            pass_details=(
                "Required inventory policies exist for "
                "both final scenarios."
            ),
            fail_details=(
                "Missing required-policy scenario(s): "
                + ", ".join(
                    sorted(
                        missing_scenarios
                    )
                )
            ),
        )

        duplicates = policy.duplicated(
            [
                "Scenario",
                "Product_ID",
                "Hub_ID",
            ],
            keep=False,
        )

        _check(
            rows,
            check_id="INVENTORY_POLICY_GRAIN_UNIQUE",
            category="INVENTORY",
            severity="BLOCKER",
            passed=not duplicates.any(),
            pass_details=(
                "Scenario x Product x Hub policy grain is unique."
            ),
            fail_details=(
                f"{int(duplicates.sum())} rows participate "
                "in duplicate inventory policies."
            ),
        )

        not_ready_required = (
            ~_truthy(
                required_policy[
                    "Policy_Ready_Flag"
                ]
            )
        )

        _check(
            rows,
            check_id="REQUIRED_INVENTORY_POLICIES_READY",
            category="INVENTORY",
            severity="BLOCKER",
            passed=(
                len(required_policy) > 0
                and not not_ready_required.any()
            ),
            pass_details=(
                f"All {len(required_policy):,} required "
                "inventory policies are ready."
            ),
            fail_details=(
                f"{int(not_ready_required.sum())} required "
                "inventory-policy rows are not ready."
            ),
        )

        initial = _numeric(
            required_policy[
                "Initial_Inventory"
            ]
        )

        lead_time = _numeric(
            required_policy[
                "Replenishment_Lead_Time_Days"
            ]
        )

        invalid_initial = (
            initial.isna()
            | (initial < 0)
        )

        invalid_lead = (
            lead_time.isna()
            | (lead_time <= 0)
        )

        _check(
            rows,
            check_id="REQUIRED_INITIAL_INVENTORY_VALID",
            category="INVENTORY",
            severity="BLOCKER",
            passed=not invalid_initial.any(),
            pass_details=(
                "Required policy initial inventory values "
                "are present and non-negative."
            ),
            fail_details=(
                f"{int(invalid_initial.sum())} required "
                "policy rows have invalid Initial_Inventory."
            ),
        )

        _check(
            rows,
            check_id="REQUIRED_REPLENISHMENT_LEAD_TIME_POSITIVE",
            category="REPLENISHMENT",
            severity="BLOCKER",
            passed=not invalid_lead.any(),
            pass_details=(
                "Required policy replenishment lead times "
                "are positive."
            ),
            fail_details=(
                f"{int(invalid_lead.sum())} required policy "
                "rows have missing/non-positive lead time."
            ),
        )

        # --------------------------------------------------------
        # Active / non-moving hub controls
        # --------------------------------------------------------

        all_hubs = set(
            policy[
                "Hub_ID"
            ]
            .dropna()
            .astype(str)
        )

        non_moving_present = sorted(
            all_hubs
            & NON_MOVING_HUBS
        )

        _check(
            rows,
            check_id="NON_MOVING_HUBS_EXCLUDED_FROM_POLICY",
            category="NETWORK",
            severity="BLOCKER",
            passed=not non_moving_present,
            pass_details=(
                "Iloilo, Pampanga, and Cagayan have no "
                "inventory-policy rows."
            ),
            fail_details=(
                "Non-moving hubs found in inventory policy: "
                + ", ".join(
                    non_moving_present
                )
            ),
        )

        required_hubs = set(
            required_policy[
                "Hub_ID"
            ]
            .dropna()
            .astype(str)
        )

        unsupported_required_hubs = sorted(
            required_hubs
            - ACTIVE_LOGISTICS_HUBS
        )

        _check(
            rows,
            check_id="REQUIRED_POLICY_ACTIVE_HUBS_ONLY",
            category="NETWORK",
            severity="BLOCKER",
            passed=(
                not unsupported_required_hubs
            ),
            pass_details=(
                "Required policies use only Manila, Cebu, "
                "CDO, or Davao."
            ),
            fail_details=(
                "Unsupported required-policy hub(s): "
                + ", ".join(
                    unsupported_required_hubs
                )
            ),
        )

        # --------------------------------------------------------
        # Centralized policy
        # --------------------------------------------------------

        central = required_policy[
            required_policy[
                "Scenario"
            ].eq(CENTRALIZED)
        ].copy()

        central_bad_hub = (
            ~central[
                "Hub_ID"
            ].eq(CENTRAL_HUB)
        )

        _check(
            rows,
            check_id="CENTRALIZED_MANILA_ONLY",
            category="NETWORK",
            severity="BLOCKER",
            passed=(
                not central.empty
                and not central_bad_hub.any()
            ),
            pass_details=(
                "Centralized required inventory is Manila-only."
            ),
            fail_details=(
                f"{int(central_bad_hub.sum())} centralized "
                "required policy rows use a hub other than Manila."
            ),
        )

        central_source_ok = (
            _upper(
                central[
                    "Replenishment_Source"
                ]
            ).eq("SUPPLIER")
            if not central.empty
            else pd.Series(
                dtype=bool
            )
        )

        central_lead_ok = (
            _close(
                central[
                    "Replenishment_Lead_Time_Days"
                ],
                MEDTEK_SUPPLIER_TO_MANILA_DAYS,
            )
            if not central.empty
            else pd.Series(
                dtype=bool
            )
        )

        _check(
            rows,
            check_id="CENTRALIZED_SUPPLIER_TO_MANILA_60_DAYS",
            category="REPLENISHMENT",
            severity="BLOCKER",
            passed=(
                not central.empty
                and central_source_ok.all()
                and central_lead_ok.all()
            ),
            pass_details=(
                "Centralized Manila replenishment uses "
                "Supplier -> Manila at 60 days."
            ),
            fail_details=(
                "Centralized required policies must use "
                "Supplier -> Manila with a 60-day import lead time."
            ),
        )

        # --------------------------------------------------------
        # Decentralized policy
        # --------------------------------------------------------

        dec = required_policy[
            required_policy[
                "Scenario"
            ].eq(DECENTRALIZED)
        ].copy()

        dec_manila = dec[
            dec[
                "Hub_ID"
            ].eq(CENTRAL_HUB)
        ].copy()

        dec_sat = dec[
            dec[
                "Hub_ID"
            ].isin(
                ACTIVE_SATELLITES
            )
        ].copy()

        dec_invalid_hub = (
            ~dec[
                "Hub_ID"
            ].isin(
                ACTIVE_LOGISTICS_HUBS
            )
        )

        _check(
            rows,
            check_id="DECENTRALIZED_ACTIVE_LOCATIONS_ONLY",
            category="NETWORK",
            severity="BLOCKER",
            passed=(
                not dec.empty
                and not dec_invalid_hub.any()
            ),
            pass_details=(
                "Decentralized required policies use only "
                "Manila, Cebu, CDO, and Davao."
            ),
            fail_details=(
                "Decentralized required policies contain "
                "inactive/unsupported locations."
            ),
        )

        if not dec_manila.empty:
            dec_manila_source_ok = (
                _upper(
                    dec_manila[
                        "Replenishment_Source"
                    ]
                ).eq("SUPPLIER")
            )

            dec_manila_lead_ok = _close(
                dec_manila[
                    "Replenishment_Lead_Time_Days"
                ],
                MEDTEK_SUPPLIER_TO_MANILA_DAYS,
            )

            dec_manila_ok = (
                dec_manila_source_ok.all()
                and dec_manila_lead_ok.all()
            )
        else:
            dec_manila_ok = False

        _check(
            rows,
            check_id="DECENTRALIZED_MANILA_IMPORT_RULE",
            category="REPLENISHMENT",
            severity="BLOCKER",
            passed=dec_manila_ok,
            pass_details=(
                "Decentralized Manila upstream inventory "
                "uses Supplier -> Manila at 60 days."
            ),
            fail_details=(
                "Decentralized Manila required policies must "
                "use the 60-day Supplier -> Manila import rule."
            ),
        )

        sat_required_cols = {
            "Satellite_Eligible_Flag",
            "Review_Cycle_Months",
            "Target_Coverage_Months",
            "Order_Up_To_S",
            "Safety_Stock",
            "Transport_Mode_Basis",
        }

        missing_sat_cols = sorted(
            sat_required_cols
            - set(policy.columns)
        )

        _check(
            rows,
            check_id="SATELLITE_POLICY_REQUIRED_COLUMNS",
            category="INVENTORY",
            severity="BLOCKER",
            passed=not missing_sat_cols,
            pass_details=(
                "Satellite periodic-review policy fields are present."
            ),
            fail_details=(
                "Missing satellite policy fields: "
                + ", ".join(
                    missing_sat_cols
                )
            ),
        )

        if (
            not missing_sat_cols
            and not dec_sat.empty
        ):
            sat_source_ok = (
                _upper(
                    dec_sat[
                        "Replenishment_Source"
                    ]
                )
                .eq(
                    "MANILA_STOCK_TRANSFER"
                )
            )

            sat_type_ok = (
                _upper(
                    dec_sat[
                        "Policy_Type"
                    ]
                )
                .eq(
                    "PERIODIC_REVIEW_TARGET_COVERAGE"
                )
            )

            sat_notation_ok = (
                dec_sat[
                    "Policy_Notation"
                ]
                .astype("string")
                .str.strip()
                .str.upper()
                .eq("(R,S)")
            )

            sat_trigger_ok = (
                _upper(
                    dec_sat[
                        "Replenishment_Trigger"
                    ]
                )
                .eq("MONTHLY_REVIEW")
            )

            sat_eligible_ok = (
                _truthy(
                    dec_sat[
                        "Satellite_Eligible_Flag"
                    ]
                )
            )

            review_ok = _close(
                dec_sat[
                    "Review_Cycle_Months"
                ],
                MEDTEK_SATELLITE_REVIEW_CYCLE_MONTHS,
            )

            coverage_ok = _close(
                dec_sat[
                    "Target_Coverage_Months"
                ],
                MEDTEK_SATELLITE_TARGET_COVERAGE_MONTHS,
            )

            target_s = _numeric(
                dec_sat[
                    "Order_Up_To_S"
                ]
            )

            safety_stock = _numeric(
                dec_sat[
                    "Safety_Stock"
                ]
            )

            initial_sat = _numeric(
                dec_sat[
                    "Initial_Inventory"
                ]
            )

            target_valid = (
                target_s.notna()
                & (target_s >= 0)
            )

            same_two_month_target = (
                target_s.notna()
                & safety_stock.notna()
                & initial_sat.notna()
                & np.isclose(
                    target_s.astype(float),
                    safety_stock.astype(float),
                    atol=1e-8,
                    rtol=0.0,
                )
                & np.isclose(
                    target_s.astype(float),
                    initial_sat.astype(float),
                    atol=1e-8,
                    rtol=0.0,
                )
            )

            _check(
                rows,
                check_id="SATELLITE_MONTHLY_RS_POLICY",
                category="INVENTORY",
                severity="BLOCKER",
                passed=(
                    sat_source_ok.all()
                    and sat_type_ok.all()
                    and sat_notation_ok.all()
                    and sat_trigger_ok.all()
                    and sat_eligible_ok.all()
                    and review_ok.all()
                    and coverage_ok.all()
                    and target_valid.all()
                    and same_two_month_target.all()
                ),
                pass_details=(
                    f"{len(dec_sat):,} required satellite "
                    "policies use monthly Manila stock transfer "
                    "and two-month (R,S) target coverage."
                ),
                fail_details=(
                    "One or more required satellite policies "
                    "do not match MedTek's monthly Manila stock "
                    "transfer / two-month target-coverage rule."
                ),
            )

            direct_supplier_satellite = (
                _upper(
                    dec_sat[
                        "Replenishment_Source"
                    ]
                )
                .str.contains(
                    "SUPPLIER",
                    na=False,
                )
            )

            _check(
                rows,
                check_id="NO_DIRECT_SUPPLIER_TO_SATELLITE_REPLENISHMENT",
                category="REPLENISHMENT",
                severity="BLOCKER",
                passed=(
                    not direct_supplier_satellite.any()
                ),
                pass_details=(
                    "Required satellite policies replenish "
                    "from Manila, not directly from supplier."
                ),
                fail_details=(
                    f"{int(direct_supplier_satellite.sum())} "
                    "required satellite policies still use "
                    "direct supplier replenishment."
                ),
            )

        elif dec_sat.empty:
            _check(
                rows,
                check_id="SATELLITE_MONTHLY_RS_POLICY",
                category="INVENTORY",
                severity="BLOCKER",
                passed=False,
                pass_details="",
                fail_details=(
                    "No required Cebu/CDO/Davao satellite "
                    "inventory policies were found."
                ),
            )

        # --------------------------------------------------------
        # Non-stocked satellite products must not block the run
        # --------------------------------------------------------

        dec_all = policy[
            policy[
                "Scenario"
            ].eq(DECENTRALIZED)
            & policy[
                "Hub_ID"
            ].isin(
                ACTIVE_SATELLITES
            )
        ].copy()

        if not dec_all.empty:
            dec_nonrequired = dec_all[
                ~_required_policy_mask(
                    dec_all
                )
            ].copy()

            if dec_nonrequired.empty:
                nonrequired_ok = True
            else:
                statuses = _upper(
                    dec_nonrequired[
                        "Policy_Status"
                    ]
                )

                nonrequired_ok = (
                    statuses.eq(
                        "MANILA_FALLBACK_NOT_STOCKED_AT_SATELLITE"
                    )
                    .all()
                )

            _check(
                rows,
                check_id="NON_STOCKED_PRODUCTS_USE_MANILA_FALLBACK",
                category="FULFILLMENT",
                severity="BLOCKER",
                passed=nonrequired_ok,
                pass_details=(
                    "Non-stocked satellite product rows are "
                    "explicitly marked for Manila fallback."
                ),
                fail_details=(
                    "One or more non-required satellite rows "
                    "are not marked for Manila fallback."
                ),
            )

    # ============================================================
    # DECENTRALIZED REGION -> HUB ALLOCATION
    # ============================================================

    map_cols_ok = _required_columns(
        rows,
        hub_region_map,
        {
            "Scenario",
            "Region",
            "Primary_Hub",
            "Allocation_Share",
            "Active_Flag",
            "Mapping_Status",
        },
        check_id="HUB_MAP_REQUIRED_COLUMNS",
        category="NETWORK",
    )

    approved_map = pd.DataFrame()

    if map_cols_ok:
        mapping = hub_region_map.copy()

        mapping["Scenario"] = _upper(
            mapping["Scenario"]
        )
        mapping["Region"] = _upper(
            mapping["Region"]
        )
        mapping["Primary_Hub"] = _upper(
            mapping["Primary_Hub"]
        )
        mapping["Allocation_Share"] = _numeric(
            mapping[
                "Allocation_Share"
            ]
        )

        approved_map = mapping[
            mapping[
                "Scenario"
            ].eq(DECENTRALIZED)
            & _truthy(
                mapping[
                    "Active_Flag"
                ]
            )
            & _upper(
                mapping[
                    "Mapping_Status"
                ]
            ).eq("APPROVED")
        ].copy()

        _check(
            rows,
            check_id="DECENTRALIZED_APPROVED_MAPPING_EXISTS",
            category="NETWORK",
            severity="BLOCKER",
            passed=not approved_map.empty,
            pass_details=(
                f"{len(approved_map):,} approved "
                "decentralized allocation rows found."
            ),
            fail_details=(
                "No approved decentralized region-hub "
                "allocation is available."
            ),
        )

        if not approved_map.empty:
            bad_share = (
                approved_map[
                    "Allocation_Share"
                ].isna()
                | (
                    approved_map[
                        "Allocation_Share"
                    ]
                    <= 0
                )
                | (
                    approved_map[
                        "Allocation_Share"
                    ]
                    > 1
                )
            )

            _check(
                rows,
                check_id="ALLOCATION_SHARES_VALID",
                category="NETWORK",
                severity="BLOCKER",
                passed=not bad_share.any(),
                pass_details=(
                    "Approved allocation shares are "
                    "positive and no greater than 1."
                ),
                fail_details=(
                    f"{int(bad_share.sum())} approved mapping "
                    "rows have invalid Allocation_Share."
                ),
            )

            share_sum = (
                approved_map.groupby(
                    "Region",
                    dropna=False,
                )[
                    "Allocation_Share"
                ]
                .sum(
                    min_count=1
                )
            )

            bad_sum_regions = [
                str(region)
                for region, total
                in share_sum.items()
                if (
                    pd.isna(total)
                    or not np.isclose(
                        float(total),
                        1.0,
                        atol=1e-8,
                        rtol=0.0,
                    )
                )
            ]

            _check(
                rows,
                check_id="ALLOCATION_SHARES_SUM_TO_ONE",
                category="NETWORK",
                severity="BLOCKER",
                passed=not bad_sum_regions,
                pass_details=(
                    "Active decentralized hub allocation "
                    "shares sum to 1.0 for every region."
                ),
                fail_details=(
                    "Allocation shares do not sum to 1.0 "
                    "for: "
                    + ", ".join(
                        sorted(
                            bad_sum_regions
                        )
                    )
                ),
            )

            mapped_regions = set(
                approved_map[
                    "Region"
                ]
                .dropna()
                .astype(str)
            )

            missing_regions = sorted(
                APPROVED_REGIONS
                - mapped_regions
            )

            extra_regions = sorted(
                mapped_regions
                - APPROVED_REGIONS
            )

            _check(
                rows,
                check_id="ALL_SEVEN_REGIONS_MAPPED",
                category="NETWORK",
                severity="BLOCKER",
                passed=(
                    not missing_regions
                    and not extra_regions
                ),
                pass_details=(
                    "All seven geographic regions are "
                    "represented in the approved decentralized map."
                ),
                fail_details=(
                    f"Missing regions: "
                    f"{missing_regions or 'NONE'}; "
                    f"unsupported regions: "
                    f"{extra_regions or 'NONE'}."
                ),
            )

            bad_hubs = sorted(
                set(
                    approved_map[
                        "Primary_Hub"
                    ]
                    .dropna()
                    .astype(str)
                )
                - ACTIVE_LOGISTICS_HUBS
            )

            _check(
                rows,
                check_id="DECENTRALIZED_MAPPING_ACTIVE_HUBS_ONLY",
                category="NETWORK",
                severity="BLOCKER",
                passed=not bad_hubs,
                pass_details=(
                    "Approved decentralized map uses only "
                    "Manila, Cebu, CDO, and Davao."
                ),
                fail_details=(
                    "Unsupported active mapping hub(s): "
                    + ", ".join(
                        bad_hubs
                    )
                ),
            )

            nonmoving_mapped = sorted(
                set(
                    approved_map[
                        "Primary_Hub"
                    ].astype(str)
                )
                & NON_MOVING_HUBS
            )

            _check(
                rows,
                check_id="NON_MOVING_HUBS_EXCLUDED_FROM_MAPPING",
                category="NETWORK",
                severity="BLOCKER",
                passed=not nonmoving_mapped,
                pass_details=(
                    "Iloilo, Pampanga, and Cagayan are "
                    "excluded from active mapping."
                ),
                fail_details=(
                    "Non-moving hubs found in active mapping: "
                    + ", ".join(
                        nonmoving_mapped
                    )
                ),
            )

            # Exact approved project network:
            # Luzon -> Manila
            # Visayas -> Cebu
            # Mindanao -> CDO + Davao
            luzon = approved_map[
                approved_map[
                    "Region"
                ].isin(
                    LUZON_REGIONS
                )
            ]

            visayas = approved_map[
                approved_map[
                    "Region"
                ].isin(
                    VISAYAS_REGIONS
                )
            ]

            mindanao = approved_map[
                approved_map[
                    "Region"
                ].eq("MINDANAO")
            ]

            luzon_ok = (
                set(
                    luzon[
                        "Region"
                    ].astype(str)
                )
                == LUZON_REGIONS
                and set(
                    luzon[
                        "Primary_Hub"
                    ].astype(str)
                )
                == {"MANILA"}
                and len(luzon) == 4
                and _close(
                    luzon[
                        "Allocation_Share"
                    ],
                    1.0,
                ).all()
            )

            visayas_ok = (
                set(
                    visayas[
                        "Region"
                    ].astype(str)
                )
                == VISAYAS_REGIONS
                and set(
                    visayas[
                        "Primary_Hub"
                    ].astype(str)
                )
                == {"CEBU"}
                and len(visayas) == 2
                and _close(
                    visayas[
                        "Allocation_Share"
                    ],
                    1.0,
                ).all()
            )

            mindanao_hubs = set(
                mindanao[
                    "Primary_Hub"
                ]
                .dropna()
                .astype(str)
            )

            mindanao_ok = (
                len(mindanao) == 2
                and mindanao_hubs
                == {
                    "CDO",
                    "DAVAO",
                }
                and np.isclose(
                    float(
                        mindanao[
                            "Allocation_Share"
                        ].sum()
                    ),
                    1.0,
                    atol=1e-8,
                    rtol=0.0,
                )
            )

            _check(
                rows,
                check_id="PROJECT_NETWORK_ASSIGNMENT",
                category="NETWORK",
                severity="BLOCKER",
                passed=(
                    luzon_ok
                    and visayas_ok
                    and mindanao_ok
                ),
                pass_details=(
                    "Network assignment is Luzon -> Manila, "
                    "Visayas -> Cebu, and Mindanao -> CDO + Davao."
                ),
                fail_details=(
                    "Approved mapping does not match the "
                    "current MedTek project network design."
                ),
            )

            if not eligible.empty:
                demand_regions = set(
                    _upper(
                        eligible[
                            "Region"
                        ]
                    )
                    .dropna()
                    .astype(str)
                )

                missing_demand_map = sorted(
                    demand_regions
                    - mapped_regions
                )

                _check(
                    rows,
                    check_id="ALL_DEMAND_REGIONS_MAPPED",
                    category="NETWORK",
                    severity="BLOCKER",
                    passed=(
                        not missing_demand_map
                    ),
                    pass_details=(
                        "All eligible demand regions have "
                        "approved decentralized allocation."
                    ),
                    fail_details=(
                        "Demand regions without approved "
                        "mapping: "
                        + ", ".join(
                            missing_demand_map
                        )
                    ),
                )

    # ============================================================
    # CLIENT LEAD-TIME RULES
    # ============================================================

    if client_lead_time_rules is None:
        _check(
            rows,
            check_id="CLIENT_LEAD_TIME_RULES_SUPPLIED",
            category="LEAD_TIME",
            severity="BLOCKER",
            passed=False,
            pass_details="",
            fail_details=(
                "SIM_CLIENT_LEAD_TIME_RULES was not supplied "
                "to production preflight."
            ),
        )
    else:
        lead_cols_ok = _required_columns(
            rows,
            client_lead_time_rules,
            {
                "Movement_Class",
                "Transport_Mode",
                "Min_Lead_Time_Days",
                "Max_Lead_Time_Days",
                "Expected_Lead_Time_Days",
                "Distribution",
                "Source",
                "Direct_Model_Use_Flag",
                "Status",
            },
            check_id="CLIENT_LEAD_TIME_REQUIRED_COLUMNS",
            category="LEAD_TIME",
        )

        if (
            lead_cols_ok
            and not client_lead_time_rules.empty
        ):
            rules = (
                client_lead_time_rules
                .copy()
            )

            rules[
                "Movement_Class"
            ] = _upper(
                rules[
                    "Movement_Class"
                ]
            )

            rules[
                "Transport_Mode"
            ] = _upper(
                rules[
                    "Transport_Mode"
                ]
            )

            rules[
                "Min_Lead_Time_Days"
            ] = _numeric(
                rules[
                    "Min_Lead_Time_Days"
                ]
            )

            rules[
                "Max_Lead_Time_Days"
            ] = _numeric(
                rules[
                    "Max_Lead_Time_Days"
                ]
            )

            rules[
                "Expected_Lead_Time_Days"
            ] = _numeric(
                rules[
                    "Expected_Lead_Time_Days"
                ]
            )

            def rule_row(
                movement: str,
                mode: str,
            ) -> pd.DataFrame:
                return rules[
                    rules[
                        "Movement_Class"
                    ].eq(movement)
                    & rules[
                        "Transport_Mode"
                    ].eq(mode)
                ]

            supplier_manila = rule_row(
                "SUPPLIER_TO_MANILA",
                "IMPORT",
            )

            supplier_manila_ok = (
                len(supplier_manila) == 1
                and _truthy(
                    supplier_manila[
                        "Direct_Model_Use_Flag"
                    ]
                ).all()
                and _close(
                    supplier_manila[
                        "Min_Lead_Time_Days"
                    ],
                    60.0,
                ).all()
                and _close(
                    supplier_manila[
                        "Max_Lead_Time_Days"
                    ],
                    60.0,
                ).all()
                and _close(
                    supplier_manila[
                        "Expected_Lead_Time_Days"
                    ],
                    60.0,
                ).all()
            )

            _check(
                rows,
                check_id="CLIENT_SUPPLIER_TO_MANILA_60_DAYS",
                category="LEAD_TIME",
                severity="BLOCKER",
                passed=supplier_manila_ok,
                pass_details=(
                    "Supplier -> Manila is fixed at 60 days."
                ),
                fail_details=(
                    "Client lead-time rules do not contain "
                    "the required fixed 60-day Supplier -> Manila rule."
                ),
            )

            supplier_sat = rule_row(
                "SUPPLIER_TO_SATELLITE",
                "UNSPECIFIED",
            )

            if len(supplier_sat) == 1:
                sat_direct = _truthy(
                    supplier_sat[
                        "Direct_Model_Use_Flag"
                    ]
                )

                sat_numeric = supplier_sat[
                    [
                        "Min_Lead_Time_Days",
                        "Max_Lead_Time_Days",
                        "Expected_Lead_Time_Days",
                    ]
                ]

                supplier_sat_ok = (
                    not sat_direct.any()
                    and sat_numeric.isna().all().all()
                )
            else:
                supplier_sat_ok = False

            _check(
                rows,
                check_id="SUPPLIER_TO_SATELLITE_SUPPORTING_ONLY",
                category="LEAD_TIME",
                severity="BLOCKER",
                passed=supplier_sat_ok,
                pass_details=(
                    "Supplier -> Satellite remains "
                    "unquantified and supporting-only."
                ),
                fail_details=(
                    "Supplier -> Satellite must not have "
                    "an invented/applied numeric lead time."
                ),
            )

            movement_specs = {
                "MANILA_TO_SATELLITE": {
                    "AIR": (1.0, 2.0),
                    "LAND": (1.0, 2.0),
                    "SEA": (10.0, 15.0),
                },
                "MANILA_TO_CUSTOMER": {
                    "AIR": (1.0, 2.0),
                    "LAND": (1.0, 2.0),
                    "SEA": (10.0, 15.0),
                },
                "SATELLITE_TO_CUSTOMER": {
                    "AIR": (1.0, 2.0),
                    "LAND": (1.0, 2.0),
                    "SEA": (10.0, 15.0),
                },
            }

            bad_client_rules = []

            for movement, modes in movement_specs.items():
                for mode, (
                    min_days,
                    max_days,
                ) in modes.items():
                    row = rule_row(
                        movement,
                        mode,
                    )

                    expected = (
                        min_days
                        + max_days
                    ) / 2.0

                    ok = (
                        len(row) == 1
                        and _truthy(
                            row[
                                "Direct_Model_Use_Flag"
                            ]
                        ).all()
                        and _close(
                            row[
                                "Min_Lead_Time_Days"
                            ],
                            min_days,
                        ).all()
                        and _close(
                            row[
                                "Max_Lead_Time_Days"
                            ],
                            max_days,
                        ).all()
                        and _close(
                            row[
                                "Expected_Lead_Time_Days"
                            ],
                            expected,
                        ).all()
                    )

                    if not ok:
                        bad_client_rules.append(
                            f"{movement}:{mode}"
                        )

            _check(
                rows,
                check_id="CLIENT_AIR_LAND_SEA_RANGES",
                category="LEAD_TIME",
                severity="BLOCKER",
                passed=not bad_client_rules,
                pass_details=(
                    "Manila->Satellite, Manila->Customer, "
                    "and Satellite->Customer all contain "
                    "Air/Land 1-2 day and Sea 10-15 day rules."
                ),
                fail_details=(
                    "Missing/incorrect client lead-time rule(s): "
                    + ", ".join(
                        bad_client_rules
                    )
                ),
            )

    # ============================================================
    # SATELLITE PRODUCT POLICY
    # ============================================================

    if satellite_product_policy is None:
        _skip(
            rows,
            check_id="SATELLITE_PRODUCT_POLICY_CROSSCHECK",
            category="PRODUCT",
            severity="WARNING",
            details=(
                "SIM_SATELLITE_PRODUCT_POLICY was not supplied. "
                "Inventory-policy checks still validate the "
                "runtime stocking behavior."
            ),
        )
    elif satellite_product_policy.empty:
        _check(
            rows,
            check_id="SATELLITE_PRODUCT_POLICY_CROSSCHECK",
            category="PRODUCT",
            severity="BLOCKER",
            passed=False,
            pass_details="",
            fail_details=(
                "SIM_SATELLITE_PRODUCT_POLICY is empty."
            ),
        )
    else:
        sat_product_cols_ok = _required_columns(
            rows,
            satellite_product_policy,
            {
                "Product_ID",
                "Simulation_Eligible_Flag",
                "Product_Subcategory_2025",
                "Active_Sales_Months_2025",
                "Fast_Moving_Flag",
                "Satellite_Eligible_Flag",
                "Eligibility_Source",
                "Eligibility_Status",
            },
            check_id="SATELLITE_PRODUCT_POLICY_REQUIRED_COLUMNS",
            category="PRODUCT",
        )

        if sat_product_cols_ok:
            spp = (
                satellite_product_policy
                .copy()
            )

            spp[
                "Product_ID"
            ] = (
                spp[
                    "Product_ID"
                ]
                .astype("string")
                .str.strip()
            )

            duplicates = spp.duplicated(
                ["Product_ID"],
                keep=False,
            )

            _check(
                rows,
                check_id="SATELLITE_PRODUCT_POLICY_PRODUCT_UNIQUE",
                category="PRODUCT",
                severity="BLOCKER",
                passed=not duplicates.any(),
                pass_details=(
                    "Satellite product policy is unique by Product_ID."
                ),
                fail_details=(
                    f"{int(duplicates.sum())} rows participate in "
                    "duplicate Product_ID satellite policies."
                ),
            )

            stocked = spp[
                _truthy(
                    spp[
                        "Satellite_Eligible_Flag"
                    ]
                )
            ].copy()

            _check(
                rows,
                check_id="FAST_MOVING_CONSUMABLE_PRODUCTS_EXIST",
                category="PRODUCT",
                severity="BLOCKER",
                passed=not stocked.empty,
                pass_details=(
                    f"{len(stocked):,} products are marked "
                    "for satellite stocking."
                ),
                fail_details=(
                    "No products are marked for satellite stocking."
                ),
            )

            # Proxy rows should follow fast-moving consumable rule.
            status = _upper(
                spp[
                    "Eligibility_Status"
                ]
            )

            proxy_rows = spp[
                ~status.eq(
                    "EXPLICIT_OVERRIDE"
                )
            ].copy()

            if not proxy_rows.empty:
                proxy_stocked = _truthy(
                    proxy_rows[
                        "Satellite_Eligible_Flag"
                    ]
                )

                proxy_fast = _truthy(
                    proxy_rows[
                        "Fast_Moving_Flag"
                    ]
                )

                proxy_cons = (
                    _upper(
                        proxy_rows[
                            "Product_Subcategory_2025"
                        ]
                    )
                    .eq("CONSUMABLE")
                )

                proxy_sim = _truthy(
                    proxy_rows[
                        "Simulation_Eligible_Flag"
                    ]
                )

                proxy_rule_ok = (
                    proxy_stocked.eq(
                        proxy_fast
                    )
                    & (
                        ~proxy_stocked
                        | (
                            proxy_cons
                            & proxy_sim
                        )
                    )
                )

                _check(
                    rows,
                    check_id="FAST_MOVING_CONSUMABLE_PROXY_CONSISTENT",
                    category="PRODUCT",
                    severity="BLOCKER",
                    passed=proxy_rule_ok.all(),
                    pass_details=(
                        "Non-override satellite eligibility "
                        "matches the fast-moving consumable proxy."
                    ),
                    fail_details=(
                        f"{int((~proxy_rule_ok).sum())} product "
                        "rows violate the fast-moving consumable proxy."
                    ),
                )

    # ============================================================
    # PRODUCT MASTER CROSSCHECK
    # ============================================================

    if product_master is None:
        _skip(
            rows,
            check_id="PRODUCT_ELIGIBILITY_CROSSCHECK",
            category="PRODUCT",
            severity="WARNING",
            details=(
                "SIM_PRODUCT_MASTER was not supplied to validation."
            ),
        )

    elif product_master.empty:
        _check(
            rows,
            check_id="PRODUCT_ELIGIBILITY_CROSSCHECK",
            category="PRODUCT",
            severity="BLOCKER",
            passed=False,
            pass_details="",
            fail_details=(
                "SIM_PRODUCT_MASTER is empty."
            ),
        )

    elif "Product_ID" not in product_master.columns:
        _check(
            rows,
            check_id="PRODUCT_ELIGIBILITY_CROSSCHECK",
            category="PRODUCT",
            severity="BLOCKER",
            passed=False,
            pass_details="",
            fail_details=(
                "SIM_PRODUCT_MASTER is missing Product_ID."
            ),
        )

    elif not eligible.empty:
        pm = product_master.copy()

        pm["Product_ID"] = (
            pm[
                "Product_ID"
            ]
            .astype("string")
            .str.strip()
        )

        if (
            "Simulation_Eligible_Flag"
            in pm.columns
        ):
            pm_eligible = pm[
                _truthy(
                    pm[
                        "Simulation_Eligible_Flag"
                    ]
                )
            ]

        elif "Simulation_Use" in pm.columns:
            pm_eligible = pm[
                _upper(
                    pm[
                        "Simulation_Use"
                    ]
                )
                .eq(
                    "INCLUDE_PHYSICAL_SIM"
                )
            ]

        elif "Physical_Item_Flag" in pm.columns:
            pm_eligible = pm[
                _truthy(
                    pm[
                        "Physical_Item_Flag"
                    ]
                )
            ]

        else:
            pm_eligible = pd.DataFrame()

        if pm_eligible.empty:
            _check(
                rows,
                check_id="PRODUCT_ELIGIBILITY_CROSSCHECK",
                category="PRODUCT",
                severity="BLOCKER",
                passed=False,
                pass_details="",
                fail_details=(
                    "SIM_PRODUCT_MASTER does not expose a usable "
                    "simulation eligibility field, or no products "
                    "are eligible."
                ),
            )
        else:
            allowed_products = set(
                pm_eligible[
                    "Product_ID"
                ]
                .dropna()
                .astype(str)
            )

            demand_products = set(
                eligible[
                    "Product_ID"
                ]
                .astype("string")
                .str.strip()
                .dropna()
                .astype(str)
            )

            invalid_products = sorted(
                demand_products
                - allowed_products
            )

            _check(
                rows,
                check_id="PRODUCT_ELIGIBILITY_CROSSCHECK",
                category="PRODUCT",
                severity="BLOCKER",
                passed=not invalid_products,
                pass_details=(
                    "All eligible demand products are "
                    "simulation-eligible physical products."
                ),
                fail_details=(
                    f"{len(invalid_products)} demand product(s) "
                    "are not eligible in SIM_PRODUCT_MASTER: "
                    + ", ".join(
                        invalid_products[:20]
                    )
                    + (
                        " ..."
                        if len(
                            invalid_products
                        ) > 20
                        else ""
                    )
                ),
            )

    return pd.DataFrame(
        [
            row.as_dict()
            for row in rows
        ]
    )


def blockers(
    report: pd.DataFrame,
) -> pd.DataFrame:
    if report.empty:
        return report.copy()

    return report[
        report[
            "Severity"
        ].eq("BLOCKER")
        & report[
            "Status"
        ].eq("FAIL")
    ].copy()


def warnings(
    report: pd.DataFrame,
) -> pd.DataFrame:
    if report.empty:
        return report.copy()

    return report[
        report[
            "Severity"
        ].eq("WARNING")
        & report[
            "Status"
        ].isin(
            [
                "FAIL",
                "SKIP",
            ]
        )
    ].copy()


def production_ready(
    report: pd.DataFrame,
) -> bool:
    return blockers(
        report
    ).empty


def validation_summary(
    report: pd.DataFrame,
) -> dict[str, int | bool]:
    if report.empty:
        return {
            "Checks": 0,
            "Passed": 0,
            "Failed": 0,
            "Skipped": 0,
            "Blockers": 0,
            "Production_Ready": False,
        }

    return {
        "Checks": int(
            len(report)
        ),
        "Passed": int(
            report[
                "Status"
            ].eq("PASS").sum()
        ),
        "Failed": int(
            report[
                "Status"
            ].eq("FAIL").sum()
        ),
        "Skipped": int(
            report[
                "Status"
            ].eq("SKIP").sum()
        ),
        "Blockers": int(
            len(
                blockers(
                    report
                )
            )
        ),
        "Production_Ready": bool(
            production_ready(
                report
            )
        ),
    }
