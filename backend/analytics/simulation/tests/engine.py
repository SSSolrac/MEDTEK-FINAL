from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import timedelta
from typing import Any

import numpy as np
import pandas as pd
import simpy


CENTRALIZED = "CENTRALIZED"
DECENTRALIZED = "DECENTRALIZED"
CENTRAL_HUB = "MANILA"

ACTIVE_LOGISTICS_HUBS = {
    "MANILA",
    "CEBU",
    "CDO",
    "DAVAO",
}

NON_MOVING_HUBS = {
    "ILOILO",
    "PAMPANGA",
    "CAGAYAN",
}

ACTIVE_SATELLITES = ACTIVE_LOGISTICS_HUBS - {CENTRAL_HUB}

# Latest MedTek-provided operating rules. These mirror the simulation-input
# builder and are also accepted from SIM_CLIENT_LEAD_TIME_RULES when supplied.
MEDTEK_SUPPLIER_TO_MANILA_DAYS = 60.0
MEDTEK_AIR_LAND_MIN_DAYS = 1.0
MEDTEK_AIR_LAND_MAX_DAYS = 2.0
MEDTEK_SEA_MIN_DAYS = 10.0
MEDTEK_SEA_MAX_DAYS = 15.0


class SimulationInputError(ValueError):
    """Raised when required simulation inputs are missing or inconsistent."""


def _as_bool(value: Any) -> bool:
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if pd.isna(value):
        return False
    return str(value).strip().upper() in {
        "TRUE",
        "T",
        "YES",
        "Y",
        "1",
        "1.0",
        "READY",
        "ELIGIBLE",
        "INCLUDE",
        "INCLUDED",
    }


def _clean(value: Any) -> str:
    if pd.isna(value):
        return ""
    return str(value).strip().upper()


def _safe_float(value: Any, default: float = np.nan) -> float:
    if pd.isna(value):
        return float(default)
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _positive_or_nan(value: Any) -> float:
    number = _safe_float(value)
    if np.isnan(number) or number <= 0:
        return np.nan
    return number


@dataclass
class InventoryState:
    scenario: str
    product_id: str
    hub_id: str

    on_hand: float
    on_order: float
    backorders: float

    policy_type: str
    policy_notation: str
    policy_source: str

    replenishment_source: str
    replenishment_trigger: str
    replenishment_order_logic: str

    replenishment_lead_time_days: float
    lead_time_source: str
    transport_mode_basis: str

    review_cycle_days: float
    target_coverage_days: float

    reorder_point_s: float
    order_up_to_s: float

    satellite_eligible_flag: bool
    required_policy_flag: bool
    policy_status: str

    @property
    def inventory_position(self) -> float:
        return self.on_hand + self.on_order - self.backorders


class EventLogger:
    def __init__(self, start_date: pd.Timestamp):
        self.start_date = pd.Timestamp(start_date)
        self.rows: list[dict[str, Any]] = []

    def log(self, **kwargs) -> None:
        sim_day = float(kwargs.pop("sim_day"))
        self.rows.append(
            {
                "Simulation_Day": sim_day,
                "Event_Date": (
                    self.start_date + timedelta(days=sim_day)
                ).strftime("%Y-%m-%d"),
                **kwargs,
            }
        )

    def to_frame(self) -> pd.DataFrame:
        if not self.rows:
            return pd.DataFrame()

        out = pd.DataFrame(self.rows)

        sort_cols = [
            col
            for col in [
                "Simulation_Day",
                "Event_Type",
                "Product_ID",
                "Hub_ID",
            ]
            if col in out.columns
        ]

        return (
            out.sort_values(
                sort_cols,
                na_position="last",
                kind="stable",
            )
            .reset_index(drop=True)
        )


class MedTekSimulation:
    """
    SimPy engine aligned with the latest MedTek operating rules.

    CENTRALIZED
        Supplier -> Manila -> Customer

    DECENTRALIZED
        Supplier -> Manila -> active satellite -> Customer
        plus Manila fulfillment for Luzon and Manila fallback for
        products that are not stocked at satellites.

    Locked network rules
    --------------------
    - Active inventory/fulfillment locations:
        Manila, Cebu, CDO, Davao.
    - Iloilo, Pampanga, and Cagayan are non-moving and excluded.
    - One region may map to more than one hub through Allocation_Share.
      This is required for Mindanao -> CDO + Davao.
    - Satellite replenishment comes from Manila, not directly from the supplier.
    - Satellite inventory is periodic-review / target-coverage inventory.
      Replenishment is reviewed monthly; the builder supplies the target S.
    - Supplier -> Manila importation uses the client-provided 60-day lead time.
    - Manila -> satellite transfer mode is sampled from the historical mode mix
      stored in Transport_Mode_Basis when available. The sampled transit time
      then uses MedTek's client-provided ranges:
        Air/Land: 1-2 days
        Sea:      10-15 days
    - Non-stocked regional products route directly to Manila. A missing
      satellite stocking policy does not create a false satellite stockout.

    Notes on customer delivery
    --------------------------
    The client supplied mode-specific customer-delivery lead-time ranges but did
    not provide a rule assigning Air/Land versus Sea to every future customer
    demand row. This engine therefore logs fulfillment immediately and exposes
    delivery-mode fields for a later runner/routing layer. It does not silently
    invent a customer delivery mode.
    """

    def __init__(
        self,
        *,
        scenario: str,
        demand: pd.DataFrame,
        inventory_policy: pd.DataFrame,
        hub_region_map: pd.DataFrame,
        allow_partial_fulfillment: bool = True,
        backorder_allowed: bool = True,
        client_lead_time_rules: pd.DataFrame | None = None,
        random_seed: int = 42,
    ):
        self.scenario = _clean(scenario)

        if self.scenario not in {CENTRALIZED, DECENTRALIZED}:
            raise SimulationInputError(
                f"Unsupported scenario: {scenario}"
            )

        self.allow_partial_fulfillment = bool(
            allow_partial_fulfillment
        )
        self.backorder_allowed = bool(
            backorder_allowed
        )

        self.demand = self._prepare_demand(demand)
        self.inventory_policy = inventory_policy.copy()
        self.hub_region_map = hub_region_map.copy()
        self.client_lead_time_rules = (
            client_lead_time_rules.copy()
            if client_lead_time_rules is not None
            else pd.DataFrame()
        )

        self.rng = np.random.default_rng(int(random_seed))

        self._validate_inputs()

        self.start_date = pd.Timestamp(
            self.demand["Forecast_Week"].min()
        )
        self.last_demand_date = pd.Timestamp(
            self.demand["Forecast_Week"].max()
        )
        self.last_demand_day = float(
            (
                self.last_demand_date
                - self.start_date
            ).days
        )

        self.env = simpy.Environment()
        self.logger = EventLogger(self.start_date)

        self.inventory: dict[
            tuple[str, str],
            InventoryState,
        ] = {}

        # Region -> [(Hub_ID, Allocation_Share), ...]
        self.region_allocations: dict[
            str,
            list[tuple[str, float]],
        ] = {}

        # Legacy compatibility for callers that inspect region_to_hub.
        # It contains a value only for single-hub regions.
        self.region_to_hub: dict[str, str] = {}

        # Replenishment requests that could not immediately leave Manila.
        # Key = (Product_ID, Satellite_Hub).
        self.transfer_backorders: dict[
            tuple[str, str],
            float,
        ] = {}

        self._lead_time_rules = (
            self._prepare_client_lead_time_rules(
                self.client_lead_time_rules
            )
        )

        self._build_region_map()
        self._build_inventory()

    # ------------------------------------------------------------------
    # Input preparation / validation
    # ------------------------------------------------------------------

    @staticmethod
    def _prepare_demand(
        demand: pd.DataFrame,
    ) -> pd.DataFrame:
        required = {
            "Product_ID",
            "Region",
            "Forecast_Week",
            "Regional_Forecast_Qty",
            "Simulation_Eligible_Flag",
        }

        missing = required - set(demand.columns)
        if missing:
            raise SimulationInputError(
                "SIM_DEMAND_INPUT missing: "
                + ", ".join(sorted(missing))
            )

        df = demand.copy()

        df["Product_ID"] = (
            df["Product_ID"]
            .astype("string")
            .str.strip()
        )
        df["Region"] = (
            df["Region"]
            .astype("string")
            .str.strip()
            .str.upper()
        )
        df["Forecast_Week"] = pd.to_datetime(
            df["Forecast_Week"],
            errors="coerce",
        )
        df["Regional_Forecast_Qty"] = pd.to_numeric(
            df["Regional_Forecast_Qty"],
            errors="coerce",
        )

        eligible = (
            df["Simulation_Eligible_Flag"]
            .map(_as_bool)
            .fillna(False)
        )
        df = df[eligible].copy()

        if df.empty:
            raise SimulationInputError(
                "No simulation-eligible demand rows."
            )

        if df["Forecast_Week"].isna().any():
            raise SimulationInputError(
                "Invalid Forecast_Week in demand."
            )

        if df["Regional_Forecast_Qty"].isna().any():
            raise SimulationInputError(
                "Missing Regional_Forecast_Qty in demand."
            )

        if (df["Regional_Forecast_Qty"] < 0).any():
            raise SimulationInputError(
                "Negative forecast demand detected."
            )

        return (
            df.sort_values(
                [
                    "Forecast_Week",
                    "Product_ID",
                    "Region",
                ]
            )
            .reset_index(drop=True)
        )

    def _validate_inputs(self) -> None:
        if self.inventory_policy.empty:
            raise SimulationInputError(
                "SIM_INVENTORY_POLICY is empty."
            )

        required_policy_cols = {
            "Scenario",
            "Product_ID",
            "Hub_ID",
            "Initial_Inventory",
            "Policy_Ready_Flag",
            "Replenishment_Lead_Time_Days",
            "Lead_Time_Source",
        }

        missing = (
            required_policy_cols
            - set(self.inventory_policy.columns)
        )
        if missing:
            raise SimulationInputError(
                "SIM_INVENTORY_POLICY missing: "
                + ", ".join(sorted(missing))
            )

        policy = self.inventory_policy.copy()
        policy["Scenario"] = (
            policy["Scenario"]
            .astype("string")
            .str.upper()
        )
        policy["Hub_ID"] = (
            policy["Hub_ID"]
            .astype("string")
            .str.upper()
        )

        if "Required_Policy_Flag" in policy.columns:
            required_mask = policy[
                "Required_Policy_Flag"
            ].map(_as_bool)
        else:
            # Legacy compatibility: before the current builder every
            # scenario row was considered required.
            required_mask = policy[
                "Scenario"
            ].eq(self.scenario)

        scenario_required = policy[
            policy["Scenario"].eq(self.scenario)
            & required_mask
        ].copy()

        if scenario_required.empty:
            raise SimulationInputError(
                f"No required inventory policy for {self.scenario}."
            )

        not_ready = ~scenario_required[
            "Policy_Ready_Flag"
        ].map(_as_bool)

        if not_ready.any():
            raise SimulationInputError(
                f"{int(not_ready.sum())} required inventory-policy "
                f"rows are not ready for {self.scenario}."
            )

        duplicate_required = scenario_required.duplicated(
            [
                "Scenario",
                "Product_ID",
                "Hub_ID",
            ],
            keep=False,
        )

        if duplicate_required.any():
            raise SimulationInputError(
                f"{int(duplicate_required.sum())} rows participate in "
                "duplicate required Scenario x Product x Hub policies."
            )

        initial = pd.to_numeric(
            scenario_required["Initial_Inventory"],
            errors="coerce",
        )
        if initial.isna().any() or (initial < 0).any():
            raise SimulationInputError(
                f"Invalid Initial_Inventory in {self.scenario} "
                "required policies."
            )

        lead = pd.to_numeric(
            scenario_required[
                "Replenishment_Lead_Time_Days"
            ],
            errors="coerce",
        )
        if lead.isna().any() or (lead <= 0).any():
            raise SimulationInputError(
                f"Required {self.scenario} policies must have "
                "positive replenishment lead times."
            )

        invalid_hubs = sorted(
            set(
                scenario_required["Hub_ID"]
                .dropna()
                .astype(str)
            )
            - ACTIVE_LOGISTICS_HUBS
        )
        if invalid_hubs:
            raise SimulationInputError(
                "Required inventory policies use inactive/unsupported "
                "locations: "
                + ", ".join(invalid_hubs)
            )

        if set(
            scenario_required["Hub_ID"].astype(str)
        ) & NON_MOVING_HUBS:
            raise SimulationInputError(
                "Non-moving locations cannot have required "
                "inventory policies."
            )

        if self.scenario == DECENTRALIZED:
            satellite_rows = scenario_required[
                scenario_required["Hub_ID"].isin(
                    ACTIVE_SATELLITES
                )
            ].copy()

            if not satellite_rows.empty:
                if "Replenishment_Source" not in satellite_rows.columns:
                    raise SimulationInputError(
                        "Decentralized satellite policies must include "
                        "Replenishment_Source."
                    )

                bad_source = ~(
                    satellite_rows[
                        "Replenishment_Source"
                    ]
                    .astype("string")
                    .str.upper()
                    .eq("MANILA_STOCK_TRANSFER")
                )

                if bad_source.any():
                    raise SimulationInputError(
                        "Active satellite replenishment must be "
                        "Manila -> satellite stock transfer, not direct "
                        "Supplier -> satellite."
                    )

                if "Review_Cycle_Weeks" not in satellite_rows.columns:
                    raise SimulationInputError(
                        "Satellite periodic-review policies require "
                        "Review_Cycle_Weeks."
                    )

                review_weeks = pd.to_numeric(
                    satellite_rows[
                        "Review_Cycle_Weeks"
                    ],
                    errors="coerce",
                )
                if (
                    review_weeks.isna().any()
                    or (review_weeks <= 0).any()
                ):
                    raise SimulationInputError(
                        "Satellite periodic-review policies require a "
                        "positive review cycle."
                    )

                if "Order_Up_To_S" not in satellite_rows.columns:
                    raise SimulationInputError(
                        "Satellite target-coverage policies require "
                        "Order_Up_To_S."
                    )

                target = pd.to_numeric(
                    satellite_rows[
                        "Order_Up_To_S"
                    ],
                    errors="coerce",
                )
                if target.isna().any() or (target < 0).any():
                    raise SimulationInputError(
                        "Satellite target stock S is invalid."
                    )

            self._validate_decentralized_mapping()

    def _validate_decentralized_mapping(
        self,
    ) -> None:
        required = {
            "Scenario",
            "Region",
            "Primary_Hub",
            "Active_Flag",
            "Mapping_Status",
            "Allocation_Share",
        }

        missing = required - set(
            self.hub_region_map.columns
        )
        if missing:
            raise SimulationInputError(
                "SIM_HUB_REGION_MAP missing: "
                + ", ".join(sorted(missing))
            )

        mapping = self.hub_region_map.copy()
        mapping["Scenario"] = (
            mapping["Scenario"]
            .astype("string")
            .str.upper()
        )
        mapping["Region"] = (
            mapping["Region"]
            .astype("string")
            .str.upper()
        )
        mapping["Primary_Hub"] = (
            mapping["Primary_Hub"]
            .astype("string")
            .str.upper()
        )
        mapping["Allocation_Share"] = pd.to_numeric(
            mapping["Allocation_Share"],
            errors="coerce",
        )

        mapping = mapping[
            mapping["Scenario"].eq(DECENTRALIZED)
            & mapping["Active_Flag"].map(_as_bool)
            & (
                mapping["Mapping_Status"]
                .astype("string")
                .str.upper()
                .eq("APPROVED")
            )
        ].copy()

        if mapping.empty:
            raise SimulationInputError(
                "No approved decentralized Region -> Hub mapping."
            )

        if mapping["Allocation_Share"].isna().any():
            raise SimulationInputError(
                "Approved decentralized mapping contains missing "
                "Allocation_Share."
            )

        if (
            (mapping["Allocation_Share"] <= 0)
            | (mapping["Allocation_Share"] > 1)
        ).any():
            raise SimulationInputError(
                "Approved decentralized Allocation_Share must be "
                "greater than 0 and no greater than 1."
            )

        invalid_hubs = sorted(
            set(
                mapping["Primary_Hub"]
                .dropna()
                .astype(str)
            )
            - ACTIVE_LOGISTICS_HUBS
        )
        if invalid_hubs:
            raise SimulationInputError(
                "Unsupported decentralized location(s): "
                + ", ".join(invalid_hubs)
            )

        if set(
            mapping["Primary_Hub"].astype(str)
        ) & NON_MOVING_HUBS:
            raise SimulationInputError(
                "Non-moving locations appear in active "
                "decentralized mapping."
            )

        share_sum = mapping.groupby(
            "Region"
        )["Allocation_Share"].sum()

        bad_regions = [
            str(region)
            for region, total in share_sum.items()
            if not np.isclose(
                float(total),
                1.0,
                atol=1e-8,
            )
        ]
        if bad_regions:
            raise SimulationInputError(
                "Decentralized hub allocation shares must sum to "
                "1.0 per region. Invalid: "
                + ", ".join(sorted(bad_regions))
            )

        demand_regions = set(
            self.demand["Region"]
            .dropna()
            .astype(str)
            .str.upper()
        )
        mapped_regions = set(
            mapping["Region"]
            .dropna()
            .astype(str)
        )

        missing_regions = sorted(
            demand_regions - mapped_regions
        )
        if missing_regions:
            raise SimulationInputError(
                "Demand regions without approved hub mapping: "
                + ", ".join(missing_regions)
            )

    # ------------------------------------------------------------------
    # Client lead-time rules
    # ------------------------------------------------------------------

    @staticmethod
    def _prepare_client_lead_time_rules(
        rules: pd.DataFrame,
    ) -> dict[tuple[str, str], dict[str, float | str]]:
        out: dict[
            tuple[str, str],
            dict[str, float | str],
        ] = {}

        if rules is None or rules.empty:
            return out

        required = {
            "Movement_Class",
            "Transport_Mode",
            "Min_Lead_Time_Days",
            "Max_Lead_Time_Days",
            "Expected_Lead_Time_Days",
            "Direct_Model_Use_Flag",
        }
        missing = required - set(rules.columns)
        if missing:
            raise SimulationInputError(
                "SIM_CLIENT_LEAD_TIME_RULES missing: "
                + ", ".join(sorted(missing))
            )

        for _, row in rules.iterrows():
            if not _as_bool(
                row["Direct_Model_Use_Flag"]
            ):
                continue

            movement = _clean(
                row["Movement_Class"]
            )
            mode = _clean(
                row["Transport_Mode"]
            )

            out[(movement, mode)] = {
                "min": _safe_float(
                    row["Min_Lead_Time_Days"]
                ),
                "max": _safe_float(
                    row["Max_Lead_Time_Days"]
                ),
                "expected": _safe_float(
                    row["Expected_Lead_Time_Days"]
                ),
                "distribution": _clean(
                    row.get(
                        "Distribution",
                        "FIXED",
                    )
                ),
                "source": str(
                    row.get(
                        "Source",
                        "CLIENT_RULE",
                    )
                ),
            }

        return out

    def _lead_time_rule(
        self,
        movement_class: str,
        mode: str,
    ) -> dict[str, float | str]:
        key = (
            _clean(movement_class),
            _clean(mode),
        )

        if key in self._lead_time_rules:
            return self._lead_time_rules[key]

        movement = key[0]
        mode = key[1]

        if (
            movement == "SUPPLIER_TO_MANILA"
            and mode in {"IMPORT", "UNSPECIFIED", ""}
        ):
            return {
                "min": MEDTEK_SUPPLIER_TO_MANILA_DAYS,
                "max": MEDTEK_SUPPLIER_TO_MANILA_DAYS,
                "expected": MEDTEK_SUPPLIER_TO_MANILA_DAYS,
                "distribution": "FIXED",
                "source": "MEDTEK_PROVIDED_RUNTIME_DEFAULT",
            }

        if movement in {
            "MANILA_TO_SATELLITE",
            "MANILA_TO_CUSTOMER",
            "SATELLITE_TO_CUSTOMER",
        }:
            if mode in {"AIR", "LAND"}:
                return {
                    "min": MEDTEK_AIR_LAND_MIN_DAYS,
                    "max": MEDTEK_AIR_LAND_MAX_DAYS,
                    "expected": (
                        MEDTEK_AIR_LAND_MIN_DAYS
                        + MEDTEK_AIR_LAND_MAX_DAYS
                    ) / 2.0,
                    "distribution": "UNIFORM",
                    "source": "MEDTEK_PROVIDED_RUNTIME_DEFAULT",
                }

            if mode == "SEA":
                return {
                    "min": MEDTEK_SEA_MIN_DAYS,
                    "max": MEDTEK_SEA_MAX_DAYS,
                    "expected": (
                        MEDTEK_SEA_MIN_DAYS
                        + MEDTEK_SEA_MAX_DAYS
                    ) / 2.0,
                    "distribution": "UNIFORM",
                    "source": "MEDTEK_PROVIDED_RUNTIME_DEFAULT",
                }

        raise SimulationInputError(
            "No client lead-time rule for "
            f"{movement_class} / {mode}."
        )

    def _sample_lead_time(
        self,
        movement_class: str,
        mode: str,
    ) -> float:
        rule = self._lead_time_rule(
            movement_class,
            mode,
        )

        low = _safe_float(rule["min"])
        high = _safe_float(rule["max"])
        expected = _safe_float(
            rule["expected"]
        )
        distribution = _clean(
            rule["distribution"]
        )

        if (
            distribution == "UNIFORM"
            and not np.isnan(low)
            and not np.isnan(high)
        ):
            if high < low:
                raise SimulationInputError(
                    "Client lead-time range has max < min."
                )
            return float(
                self.rng.uniform(low, high)
            )

        if not np.isnan(expected):
            return float(expected)

        if (
            not np.isnan(low)
            and not np.isnan(high)
        ):
            return float((low + high) / 2.0)

        raise SimulationInputError(
            "Lead-time rule has no usable numeric value."
        )

    # ------------------------------------------------------------------
    # Region allocation and inventory construction
    # ------------------------------------------------------------------

    def _build_region_map(self) -> None:
        if self.scenario == CENTRALIZED:
            for region in (
                self.demand["Region"]
                .dropna()
                .unique()
            ):
                region_key = _clean(region)
                self.region_allocations[
                    region_key
                ] = [
                    (CENTRAL_HUB, 1.0)
                ]
                self.region_to_hub[
                    region_key
                ] = CENTRAL_HUB
            return

        mapping = self.hub_region_map.copy()
        mapping["Scenario"] = (
            mapping["Scenario"]
            .astype("string")
            .str.upper()
        )
        mapping["Region"] = (
            mapping["Region"]
            .astype("string")
            .str.upper()
        )
        mapping["Primary_Hub"] = (
            mapping["Primary_Hub"]
            .astype("string")
            .str.upper()
        )
        mapping["Allocation_Share"] = pd.to_numeric(
            mapping["Allocation_Share"],
            errors="coerce",
        )

        mapping = mapping[
            mapping["Scenario"].eq(DECENTRALIZED)
            & mapping["Active_Flag"].map(_as_bool)
            & (
                mapping["Mapping_Status"]
                .astype("string")
                .str.upper()
                .eq("APPROVED")
            )
        ].copy()

        for region, group in mapping.groupby(
            "Region",
            sort=False,
        ):
            allocations: list[
                tuple[str, float]
            ] = []

            for _, row in group.iterrows():
                hub = _clean(
                    row["Primary_Hub"]
                )
                share = float(
                    row["Allocation_Share"]
                )

                if hub not in ACTIVE_LOGISTICS_HUBS:
                    raise SimulationInputError(
                        f"Unsupported decentralized location: {hub}"
                    )

                allocations.append(
                    (hub, share)
                )

            self.region_allocations[
                _clean(region)
            ] = allocations

            if len(allocations) == 1:
                self.region_to_hub[
                    _clean(region)
                ] = allocations[0][0]

    def _policy_row_to_state(
        self,
        row: pd.Series,
        *,
        scenario_override: str | None = None,
        policy_source_suffix: str = "",
    ) -> InventoryState:
        review_cycle_weeks = _safe_float(
            row.get(
                "Review_Cycle_Weeks",
                np.nan,
            )
        )
        target_coverage_weeks = _safe_float(
            row.get(
                "Target_Coverage_Weeks",
                np.nan,
            )
        )

        policy_source = str(
            row.get(
                "Policy_Source",
                "",
            )
        )

        if policy_source_suffix:
            policy_source = (
                policy_source
                + policy_source_suffix
            )

        return InventoryState(
            scenario=(
                scenario_override
                or _clean(row["Scenario"])
            ),
            product_id=str(
                row["Product_ID"]
            ).strip(),
            hub_id=_clean(
                row["Hub_ID"]
            ),
            on_hand=max(
                _safe_float(
                    row["Initial_Inventory"],
                    default=0.0,
                ),
                0.0,
            ),
            on_order=max(
                _safe_float(
                    row.get(
                        "Initial_On_Order",
                        0.0,
                    ),
                    default=0.0,
                ),
                0.0,
            ),
            backorders=max(
                _safe_float(
                    row.get(
                        "Initial_Backorder",
                        0.0,
                    ),
                    default=0.0,
                ),
                0.0,
            ),
            policy_type=_clean(
                row.get(
                    "Policy_Type",
                    "LEGACY",
                )
            ),
            policy_notation=str(
                row.get(
                    "Policy_Notation",
                    "",
                )
            ),
            policy_source=policy_source,
            replenishment_source=_clean(
                row.get(
                    "Replenishment_Source",
                    "",
                )
            ),
            replenishment_trigger=_clean(
                row.get(
                    "Replenishment_Trigger",
                    "",
                )
            ),
            replenishment_order_logic=str(
                row.get(
                    "Replenishment_Order_Logic",
                    "",
                )
            ),
            replenishment_lead_time_days=float(
                row[
                    "Replenishment_Lead_Time_Days"
                ]
            ),
            lead_time_source=str(
                row["Lead_Time_Source"]
            ),
            transport_mode_basis=str(
                row.get(
                    "Transport_Mode_Basis",
                    "",
                )
            ),
            review_cycle_days=(
                review_cycle_weeks * 7.0
                if not np.isnan(
                    review_cycle_weeks
                )
                else np.nan
            ),
            target_coverage_days=(
                target_coverage_weeks * 7.0
                if not np.isnan(
                    target_coverage_weeks
                )
                else np.nan
            ),
            reorder_point_s=_safe_float(
                row.get(
                    "Reorder_Point_s",
                    np.nan,
                )
            ),
            order_up_to_s=_safe_float(
                row.get(
                    "Order_Up_To_S",
                    np.nan,
                )
            ),
            satellite_eligible_flag=_as_bool(
                row.get(
                    "Satellite_Eligible_Flag",
                    False,
                )
            ),
            required_policy_flag=_as_bool(
                row.get(
                    "Required_Policy_Flag",
                    True,
                )
            ),
            policy_status=str(
                row.get(
                    "Policy_Status",
                    "",
                )
            ),
        )

    def _build_inventory(self) -> None:
        policy = self.inventory_policy.copy()
        policy["Scenario"] = (
            policy["Scenario"]
            .astype("string")
            .str.upper()
        )
        policy["Hub_ID"] = (
            policy["Hub_ID"]
            .astype("string")
            .str.upper()
        )

        if "Required_Policy_Flag" in policy.columns:
            required = policy[
                "Required_Policy_Flag"
            ].map(_as_bool)
        else:
            required = pd.Series(
                True,
                index=policy.index,
            )

        ready = policy[
            "Policy_Ready_Flag"
        ].map(_as_bool)

        if self.scenario == CENTRALIZED:
            local = policy[
                policy["Scenario"].eq(CENTRALIZED)
                & required
                & ready
            ]

            for _, row in local.iterrows():
                state = self._policy_row_to_state(
                    row
                )
                self.inventory[
                    (
                        state.product_id,
                        state.hub_id,
                    )
                ] = state

            return

        # DECENTRALIZED:
        #
        # All supplier imports still physically enter Manila before either
        # Manila customer fulfillment or Manila -> satellite transfer.
        # The centralized Manila policy is based on all geographic demand and
        # therefore provides the correct upstream import-buffer proxy. Using
        # only the decentralized Manila/Luzon row would understate the stock
        # needed upstream to feed Cebu/CDO/Davao.
        central_upstream = policy[
            policy["Scenario"].eq(CENTRALIZED)
            & policy["Hub_ID"].eq(CENTRAL_HUB)
            & required
            & ready
        ]

        for _, row in central_upstream.iterrows():
            state = self._policy_row_to_state(
                row,
                scenario_override=DECENTRALIZED,
                policy_source_suffix=(
                    "__USED_AS_DECENTRALIZED_UPSTREAM_IMPORT_BUFFER"
                ),
            )
            self.inventory[
                (
                    state.product_id,
                    CENTRAL_HUB,
                )
            ] = state

        # Fallback only when a product somehow lacks a centralized upstream
        # row but has a ready decentralized Manila row.
        dec_manila = policy[
            policy["Scenario"].eq(DECENTRALIZED)
            & policy["Hub_ID"].eq(CENTRAL_HUB)
            & required
            & ready
        ]

        for _, row in dec_manila.iterrows():
            product_id = str(
                row["Product_ID"]
            ).strip()
            key = (
                product_id,
                CENTRAL_HUB,
            )

            if key in self.inventory:
                continue

            state = self._policy_row_to_state(
                row
            )
            self.inventory[key] = state

        # Only required/ready satellite policies become physical satellite
        # inventory states. Non-stocked products intentionally do not.
        dec_satellite = policy[
            policy["Scenario"].eq(DECENTRALIZED)
            & policy["Hub_ID"].isin(
                ACTIVE_SATELLITES
            )
            & required
            & ready
        ]

        for _, row in dec_satellite.iterrows():
            state = self._policy_row_to_state(
                row
            )
            self.inventory[
                (
                    state.product_id,
                    state.hub_id,
                )
            ] = state

        if not self.inventory:
            raise SimulationInputError(
                "No runtime inventory states were created."
            )

    # ------------------------------------------------------------------
    # Routing
    # ------------------------------------------------------------------

    def resolve_fulfillment_hub(
        self,
        region: str,
        product_id: str | None = None,
    ) -> str:
        """
        Legacy single-hub resolver.

        For multi-hub regions (e.g. Mindanao) callers must use
        resolve_region_allocations(). A Product_ID can be supplied for
        single-hub decentralized routing so non-stocked products fall back
        to Manila.
        """
        if self.scenario == CENTRALIZED:
            return CENTRAL_HUB

        region = _clean(region)

        allocations = self.region_allocations.get(
            region
        )
        if not allocations:
            raise SimulationInputError(
                f"No approved hub for region {region}."
            )

        if len(allocations) != 1:
            raise SimulationInputError(
                f"Region {region} has multiple approved hubs; "
                "use resolve_region_allocations()."
            )

        primary_hub = allocations[0][0]

        if (
            product_id is not None
            and primary_hub != CENTRAL_HUB
            and (
                str(product_id).strip(),
                primary_hub,
            )
            not in self.inventory
        ):
            return CENTRAL_HUB

        return primary_hub

    def resolve_region_allocations(
        self,
        region: str,
        product_id: str,
    ) -> list[dict[str, Any]]:
        """
        Resolve one customer-region demand row into one or more physical
        fulfillment allocations.

        For satellite regions:
        - if the Product x Satellite inventory state exists, use the satellite;
        - otherwise route that allocation directly to Manila as the approved
          fallback for non-stocked products.

        Multiple primary allocations that fall back to Manila are collapsed so
        the same demand is not double-counted.
        """
        region_key = _clean(region)
        product_key = str(product_id).strip()

        if self.scenario == CENTRALIZED:
            return [
                {
                    "Primary_Hub": CENTRAL_HUB,
                    "Fulfillment_Hub": CENTRAL_HUB,
                    "Allocation_Share": 1.0,
                    "Fallback_Flag": False,
                }
            ]

        raw = self.region_allocations.get(
            region_key
        )
        if not raw:
            raise SimulationInputError(
                f"No approved hub allocation for region {region_key}."
            )

        resolved: list[
            dict[str, Any]
        ] = []

        for primary_hub, share in raw:
            fulfillment_hub = primary_hub
            fallback = False

            if (
                primary_hub != CENTRAL_HUB
                and (
                    product_key,
                    primary_hub,
                )
                not in self.inventory
            ):
                fulfillment_hub = CENTRAL_HUB
                fallback = True

            if (
                product_key,
                fulfillment_hub,
            ) not in self.inventory:
                raise SimulationInputError(
                    "No inventory state for "
                    f"Product={product_key}, "
                    f"Fulfillment_Hub={fulfillment_hub}, "
                    f"Scenario={self.scenario}."
                )

            resolved.append(
                {
                    "Primary_Hub": primary_hub,
                    "Fulfillment_Hub": fulfillment_hub,
                    "Allocation_Share": float(
                        share
                    ),
                    "Fallback_Flag": fallback,
                }
            )

        # If several Mindanao allocations all fall back to Manila for a
        # non-stocked product, collapse them into one Manila fulfillment row.
        collapsed: dict[
            tuple[str, bool],
            dict[str, Any],
        ] = {}

        for item in resolved:
            key = (
                item["Fulfillment_Hub"],
                item["Fallback_Flag"],
            )

            if key not in collapsed:
                collapsed[key] = {
                    **item
                }
            else:
                collapsed[key][
                    "Allocation_Share"
                ] += item["Allocation_Share"]

                if item["Fallback_Flag"]:
                    collapsed[key][
                        "Primary_Hub"
                    ] = "MULTIPLE_SATELLITES"

        return list(
            collapsed.values()
        )

    # ------------------------------------------------------------------
    # Event logging helper
    # ------------------------------------------------------------------

    def _log_inventory_event(
        self,
        *,
        event_type: str,
        state: InventoryState,
        region: str | None,
        quantity: float | None,
        requested_qty: float | None,
        fulfilled_qty: float | None,
        unfulfilled_qty: float | None,
        inventory_before: float | None,
        lead_time_days: float | None = None,
        source: str = "",
        notes: str | None = None,
        primary_hub: str | None = None,
        allocation_share: float | None = None,
        fallback_flag: bool | None = None,
        movement_class: str | None = None,
        transport_mode: str | None = None,
    ) -> None:
        self.logger.log(
            sim_day=self.env.now,
            Scenario=self.scenario,
            Event_Type=event_type,
            Product_ID=state.product_id,
            Region=region,
            Hub_ID=state.hub_id,
            Primary_Hub=primary_hub,
            Allocation_Share=allocation_share,
            Fallback_Flag=fallback_flag,
            Quantity=quantity,
            Requested_Qty=requested_qty,
            Fulfilled_Qty=fulfilled_qty,
            Unfulfilled_Qty=unfulfilled_qty,
            Inventory_Before=inventory_before,
            Inventory_After=state.on_hand,
            On_Order=state.on_order,
            Backorders=state.backorders,
            Inventory_Position=state.inventory_position,
            Policy_Type=state.policy_type,
            Policy_Notation=state.policy_notation,
            Reorder_Point_s=state.reorder_point_s,
            Order_Up_To_S=state.order_up_to_s,
            Lead_Time_Days=lead_time_days,
            Movement_Class=movement_class,
            Transport_Mode=transport_mode,
            Source=source,
            Notes=notes,
        )

    # ------------------------------------------------------------------
    # Customer demand / fulfillment
    # ------------------------------------------------------------------

    def demand_event(
        self,
        *,
        delay_days: float,
        product_id: str,
        region: str,
        quantity: float,
    ):
        yield self.env.timeout(
            float(delay_days)
        )

        if quantity <= 0:
            return

        allocations = (
            self.resolve_region_allocations(
                region,
                product_id,
            )
        )

        for allocation in allocations:
            split_qty = (
                float(quantity)
                * float(
                    allocation[
                        "Allocation_Share"
                    ]
                )
            )

            if split_qty <= 0:
                continue

            self._process_customer_demand(
                product_id=product_id,
                region=region,
                quantity=split_qty,
                primary_hub=allocation[
                    "Primary_Hub"
                ],
                fulfillment_hub=allocation[
                    "Fulfillment_Hub"
                ],
                allocation_share=float(
                    allocation[
                        "Allocation_Share"
                    ]
                ),
                fallback_flag=bool(
                    allocation[
                        "Fallback_Flag"
                    ]
                ),
            )

    def _process_customer_demand(
        self,
        *,
        product_id: str,
        region: str,
        quantity: float,
        primary_hub: str,
        fulfillment_hub: str,
        allocation_share: float,
        fallback_flag: bool,
    ) -> None:
        key = (
            str(product_id).strip(),
            _clean(fulfillment_hub),
        )

        if key not in self.inventory:
            raise SimulationInputError(
                "No inventory state for "
                f"Product={product_id}, "
                f"Hub={fulfillment_hub}, "
                f"Scenario={self.scenario}."
            )

        state = self.inventory[key]

        if fallback_flag:
            self._log_inventory_event(
                event_type="FALLBACK_ROUTING",
                state=state,
                region=region,
                quantity=quantity,
                requested_qty=quantity,
                fulfilled_qty=None,
                unfulfilled_qty=None,
                inventory_before=state.on_hand,
                source="MANILA_FALLBACK",
                notes=(
                    "Product is not stocked at the assigned satellite; "
                    "demand routed directly to Manila without creating "
                    "a false satellite stockout."
                ),
                primary_hub=primary_hub,
                allocation_share=allocation_share,
                fallback_flag=True,
            )

        before = state.on_hand

        self._log_inventory_event(
            event_type="DEMAND_ARRIVAL",
            state=state,
            region=region,
            quantity=quantity,
            requested_qty=quantity,
            fulfilled_qty=None,
            unfulfilled_qty=None,
            inventory_before=before,
            source="SALES_FORECAST",
            primary_hub=primary_hub,
            allocation_share=allocation_share,
            fallback_flag=fallback_flag,
        )

        if self.allow_partial_fulfillment:
            fulfilled = min(
                state.on_hand,
                quantity,
            )
        else:
            fulfilled = (
                quantity
                if state.on_hand >= quantity
                else 0.0
            )

        fulfilled = max(
            float(fulfilled),
            0.0,
        )
        unfulfilled = max(
            float(quantity - fulfilled),
            0.0,
        )

        state.on_hand -= fulfilled

        if state.on_hand < -1e-9:
            raise RuntimeError(
                "Negative inventory invariant violated."
            )
        if abs(state.on_hand) < 1e-9:
            state.on_hand = 0.0

        if unfulfilled > 0:
            if self.backorder_allowed:
                state.backorders += (
                    unfulfilled
                )

            self._log_inventory_event(
                event_type="STOCKOUT",
                state=state,
                region=region,
                quantity=unfulfilled,
                requested_qty=quantity,
                fulfilled_qty=fulfilled,
                unfulfilled_qty=unfulfilled,
                inventory_before=before,
                source="DEMAND_EVENT",
                notes=(
                    "Stockout is recorded immediately. A later "
                    "replenishment/backorder fulfillment does not erase "
                    "the original stockout event."
                ),
                primary_hub=primary_hub,
                allocation_share=allocation_share,
                fallback_flag=fallback_flag,
            )

        self._log_inventory_event(
            event_type="FULFILLMENT",
            state=state,
            region=region,
            quantity=fulfilled,
            requested_qty=quantity,
            fulfilled_qty=fulfilled,
            unfulfilled_qty=unfulfilled,
            inventory_before=before,
            source="INVENTORY",
            notes=(
                "Customer delivery mode is intentionally not invented "
                "inside the inventory engine."
            ),
            primary_hub=primary_hub,
            allocation_share=allocation_share,
            fallback_flag=fallback_flag,
        )

        # Manila is the only supplier-facing import node. Each Manila demand
        # requirement creates a 60-day replacement pipeline. Ordering the full
        # requested quantity (not only the immediately fulfilled quantity)
        # also allows later supplier receipts to clear genuine backorders.
        if state.hub_id == CENTRAL_HUB:
            self._place_supplier_replenishment(
                state=state,
                quantity=quantity,
                reason="CUSTOMER_DEMAND_REPLACEMENT",
            )

        # Satellite demand intentionally does NOT trigger a continuous
        # reorder. Satellite replenishment is reviewed on the monthly cycle.

    # ------------------------------------------------------------------
    # Supplier -> Manila replenishment
    # ------------------------------------------------------------------

    def _place_supplier_replenishment(
        self,
        *,
        state: InventoryState,
        quantity: float,
        reason: str,
    ) -> None:
        if state.hub_id != CENTRAL_HUB:
            raise RuntimeError(
                "Supplier replenishment may only target Manila."
            )

        quantity = max(
            float(quantity),
            0.0,
        )
        if quantity <= 0:
            return

        lead_time = (
            state.replenishment_lead_time_days
            if (
                not np.isnan(
                    state.replenishment_lead_time_days
                )
                and state.replenishment_lead_time_days > 0
            )
            else self._sample_lead_time(
                "SUPPLIER_TO_MANILA",
                "IMPORT",
            )
        )

        before = state.on_hand
        state.on_order += quantity

        self._log_inventory_event(
            event_type="REPLENISHMENT_ORDER",
            state=state,
            region=None,
            quantity=quantity,
            requested_qty=None,
            fulfilled_qty=None,
            unfulfilled_qty=None,
            inventory_before=before,
            lead_time_days=lead_time,
            movement_class="SUPPLIER_TO_MANILA",
            transport_mode="IMPORT",
            source="SUPPLIER",
            notes=(
                "Supplier -> Manila import replacement. "
                f"Reason={reason}."
            ),
            primary_hub=CENTRAL_HUB,
            fallback_flag=False,
        )

        self.env.process(
            self._receive_supplier_replenishment(
                state=state,
                quantity=quantity,
                lead_time_days=lead_time,
            )
        )

    def _receive_supplier_replenishment(
        self,
        *,
        state: InventoryState,
        quantity: float,
        lead_time_days: float,
    ):
        yield self.env.timeout(
            float(lead_time_days)
        )

        before = state.on_hand

        state.on_order -= quantity
        if state.on_order < -1e-9:
            raise RuntimeError(
                "Negative Manila on-order invariant violated."
            )
        if abs(state.on_order) < 1e-9:
            state.on_order = 0.0

        state.on_hand += quantity

        self._log_inventory_event(
            event_type="REPLENISHMENT_RECEIPT",
            state=state,
            region=None,
            quantity=quantity,
            requested_qty=None,
            fulfilled_qty=None,
            unfulfilled_qty=None,
            inventory_before=before,
            lead_time_days=lead_time_days,
            movement_class="SUPPLIER_TO_MANILA",
            transport_mode="IMPORT",
            source="SUPPLIER",
            notes="Supplier -> Manila import receipt.",
            primary_hub=CENTRAL_HUB,
            fallback_flag=False,
        )

        self._fulfill_inventory_backorders(
            state=state,
            source="SUPPLIER_RECEIPT",
        )

        if (
            self.scenario == DECENTRALIZED
        ):
            self._dispatch_waiting_satellite_transfers(
                product_id=state.product_id
            )

    # ------------------------------------------------------------------
    # Monthly Manila -> satellite replenishment
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_mode_mix(
        value: str,
    ) -> dict[str, float]:
        text = str(value or "").strip()
        if (
            not text
            or text.upper() in {
                "NAN",
                "<NA>",
                "NONE",
            }
        ):
            return {}

        out: dict[str, float] = {}

        for part in text.split(";"):
            if "=" not in part:
                continue

            mode, share = part.split(
                "=",
                1,
            )
            mode = _clean(mode)

            if mode not in {
                "AIR",
                "LAND",
                "SEA",
            }:
                continue

            try:
                value_float = float(
                    share
                )
            except ValueError:
                continue

            if value_float > 0:
                out[mode] = value_float

        total = sum(out.values())
        if total <= 0:
            return {}

        return {
            mode: share / total
            for mode, share in out.items()
        }

    def _sample_satellite_transfer(
        self,
        state: InventoryState,
    ) -> tuple[str, float]:
        mode_mix = self._parse_mode_mix(
            state.transport_mode_basis
        )

        if mode_mix:
            modes = list(
                mode_mix.keys()
            )
            probabilities = np.array(
                [
                    mode_mix[mode]
                    for mode in modes
                ],
                dtype=float,
            )
            probabilities = (
                probabilities
                / probabilities.sum()
            )

            mode = str(
                self.rng.choice(
                    modes,
                    p=probabilities,
                )
            )

            lead_time = (
                self._sample_lead_time(
                    "MANILA_TO_SATELLITE",
                    mode,
                )
            )

            return mode, lead_time

        # No mode mix is available. Do not invent Air/Sea shares. The input
        # builder already stores a representative client-range lead time when
        # it can derive one; use that expected value as a deterministic
        # fallback and explicitly label the mode unresolved.
        if (
            not np.isnan(
                state.replenishment_lead_time_days
            )
            and state.replenishment_lead_time_days > 0
        ):
            return (
                "UNRESOLVED_EXPECTED_VALUE",
                float(
                    state.replenishment_lead_time_days
                ),
            )

        raise SimulationInputError(
            "Satellite transfer has neither historical mode mix nor "
            "a representative client-range lead time."
        )

    def _monthly_review_loop(
        self,
        state: InventoryState,
    ):
        if (
            np.isnan(
                state.review_cycle_days
            )
            or state.review_cycle_days <= 0
        ):
            raise SimulationInputError(
                "Satellite monthly policy has invalid review cycle."
            )

        next_review = float(
            state.review_cycle_days
        )

        while (
            next_review
            <= self.last_demand_day + 1e-9
        ):
            wait = max(
                next_review
                - float(self.env.now),
                0.0,
            )
            yield self.env.timeout(
                wait
            )

            self._review_satellite_inventory(
                state
            )

            next_review += (
                state.review_cycle_days
            )

    def _review_satellite_inventory(
        self,
        state: InventoryState,
    ) -> None:
        if state.hub_id not in ACTIVE_SATELLITES:
            return

        if np.isnan(
            state.order_up_to_s
        ):
            raise SimulationInputError(
                "Satellite policy has no target Order_Up_To_S."
            )

        target = max(
            float(
                state.order_up_to_s
            ),
            0.0,
        )
        ip = state.inventory_position
        requested = max(
            target - ip,
            0.0,
        )

        self._log_inventory_event(
            event_type="INVENTORY_REVIEW",
            state=state,
            region=None,
            quantity=requested,
            requested_qty=requested,
            fulfilled_qty=None,
            unfulfilled_qty=None,
            inventory_before=state.on_hand,
            source="MONTHLY_REVIEW",
            notes=(
                "Monthly periodic review: "
                "Order = max(0, Target_Stock - Inventory_Position)."
            ),
            primary_hub=state.hub_id,
            fallback_flag=False,
        )

        if requested <= 0:
            return

        self._request_satellite_transfer(
            satellite_state=state,
            requested_qty=requested,
        )

    def _request_satellite_transfer(
        self,
        *,
        satellite_state: InventoryState,
        requested_qty: float,
    ) -> None:
        product_id = (
            satellite_state.product_id
        )
        manila_key = (
            product_id,
            CENTRAL_HUB,
        )

        if manila_key not in self.inventory:
            raise SimulationInputError(
                "Satellite replenishment requires a Manila upstream "
                f"inventory state for Product={product_id}."
            )

        manila_state = self.inventory[
            manila_key
        ]
        requested_qty = max(
            float(requested_qty),
            0.0,
        )

        if requested_qty <= 0:
            return

        # Entire request is on-order from the satellite's perspective even if
        # part must wait at Manila for import replenishment.
        satellite_state.on_order += (
            requested_qty
        )

        available = max(
            manila_state.on_hand,
            0.0,
        )
        dispatched = min(
            available,
            requested_qty,
        )
        shortfall = max(
            requested_qty - dispatched,
            0.0,
        )

        # The upstream import pipeline replaces the full satellite request.
        self._place_supplier_replenishment(
            state=manila_state,
            quantity=requested_qty,
            reason=(
                "SATELLITE_STOCK_TRANSFER_REPLACEMENT:"
                + satellite_state.hub_id
            ),
        )

        if dispatched > 0:
            self._dispatch_satellite_transfer(
                manila_state=manila_state,
                satellite_state=satellite_state,
                quantity=dispatched,
                from_backlog=False,
            )

        if shortfall > 0:
            key = (
                product_id,
                satellite_state.hub_id,
            )
            self.transfer_backorders[
                key
            ] = (
                self.transfer_backorders.get(
                    key,
                    0.0,
                )
                + shortfall
            )

            self._log_inventory_event(
                event_type="TRANSFER_BACKORDER",
                state=satellite_state,
                region=None,
                quantity=shortfall,
                requested_qty=requested_qty,
                fulfilled_qty=dispatched,
                unfulfilled_qty=shortfall,
                inventory_before=satellite_state.on_hand,
                source="MANILA_STOCK_TRANSFER",
                notes=(
                    "Satellite transfer request exceeded Manila "
                    "on-hand inventory and will wait for a supplier "
                    "receipt at Manila."
                ),
                primary_hub=CENTRAL_HUB,
                fallback_flag=False,
                movement_class="MANILA_TO_SATELLITE",
            )

    def _dispatch_satellite_transfer(
        self,
        *,
        manila_state: InventoryState,
        satellite_state: InventoryState,
        quantity: float,
        from_backlog: bool,
    ) -> None:
        quantity = max(
            float(quantity),
            0.0,
        )
        if quantity <= 0:
            return

        if manila_state.on_hand + 1e-9 < quantity:
            raise RuntimeError(
                "Attempted to dispatch more satellite transfer stock "
                "than Manila has on hand."
            )

        manila_before = (
            manila_state.on_hand
        )
        manila_state.on_hand -= quantity

        if abs(
            manila_state.on_hand
        ) < 1e-9:
            manila_state.on_hand = 0.0

        mode, lead_time = (
            self._sample_satellite_transfer(
                satellite_state
            )
        )

        self._log_inventory_event(
            event_type="STOCK_TRANSFER_DISPATCH",
            state=manila_state,
            region=None,
            quantity=quantity,
            requested_qty=quantity,
            fulfilled_qty=quantity,
            unfulfilled_qty=0.0,
            inventory_before=manila_before,
            lead_time_days=lead_time,
            source="MANILA_STOCK_TRANSFER",
            notes=(
                "Dispatching previously queued transfer backlog."
                if from_backlog
                else (
                    "Monthly satellite replenishment dispatched "
                    "from Manila."
                )
            ),
            primary_hub=satellite_state.hub_id,
            fallback_flag=False,
            movement_class="MANILA_TO_SATELLITE",
            transport_mode=mode,
        )

        self.env.process(
            self._receive_satellite_transfer(
                satellite_state=(
                    satellite_state
                ),
                quantity=quantity,
                lead_time_days=lead_time,
                transport_mode=mode,
            )
        )

    def _dispatch_waiting_satellite_transfers(
        self,
        *,
        product_id: str,
    ) -> None:
        manila_key = (
            product_id,
            CENTRAL_HUB,
        )

        if manila_key not in self.inventory:
            return

        manila_state = self.inventory[
            manila_key
        ]

        for key in list(
            self.transfer_backorders.keys()
        ):
            queued_product, satellite_hub = (
                key
            )

            if queued_product != product_id:
                continue

            outstanding = (
                self.transfer_backorders[
                    key
                ]
            )

            if outstanding <= 0:
                del self.transfer_backorders[
                    key
                ]
                continue

            satellite_key = (
                product_id,
                satellite_hub,
            )
            if satellite_key not in self.inventory:
                raise RuntimeError(
                    "Transfer backlog points to missing satellite "
                    "inventory state."
                )

            available = max(
                manila_state.on_hand,
                0.0,
            )
            dispatch_qty = min(
                available,
                outstanding,
            )

            if dispatch_qty <= 0:
                return

            self._dispatch_satellite_transfer(
                manila_state=manila_state,
                satellite_state=self.inventory[
                    satellite_key
                ],
                quantity=dispatch_qty,
                from_backlog=True,
            )

            remaining = (
                outstanding
                - dispatch_qty
            )

            if remaining <= 1e-9:
                del self.transfer_backorders[
                    key
                ]
            else:
                self.transfer_backorders[
                    key
                ] = remaining

            if manila_state.on_hand <= 0:
                return

    def _receive_satellite_transfer(
        self,
        *,
        satellite_state: InventoryState,
        quantity: float,
        lead_time_days: float,
        transport_mode: str,
    ):
        yield self.env.timeout(
            float(lead_time_days)
        )

        before = (
            satellite_state.on_hand
        )

        satellite_state.on_order -= (
            quantity
        )
        if (
            satellite_state.on_order
            < -1e-9
        ):
            raise RuntimeError(
                "Negative satellite on-order invariant violated."
            )
        if abs(
            satellite_state.on_order
        ) < 1e-9:
            satellite_state.on_order = 0.0

        satellite_state.on_hand += (
            quantity
        )

        self._log_inventory_event(
            event_type="STOCK_TRANSFER_RECEIPT",
            state=satellite_state,
            region=None,
            quantity=quantity,
            requested_qty=None,
            fulfilled_qty=None,
            unfulfilled_qty=None,
            inventory_before=before,
            lead_time_days=lead_time_days,
            source="MANILA_STOCK_TRANSFER",
            notes="Monthly Manila -> satellite replenishment receipt.",
            primary_hub=CENTRAL_HUB,
            fallback_flag=False,
            movement_class="MANILA_TO_SATELLITE",
            transport_mode=transport_mode,
        )

        self._fulfill_inventory_backorders(
            state=satellite_state,
            source="STOCK_TRANSFER_RECEIPT",
        )

    # ------------------------------------------------------------------
    # Backorders
    # ------------------------------------------------------------------

    def _fulfill_inventory_backorders(
        self,
        *,
        state: InventoryState,
        source: str,
    ) -> None:
        if (
            state.backorders <= 0
            or state.on_hand <= 0
        ):
            return

        inventory_before = (
            state.on_hand
        )
        qty = min(
            state.on_hand,
            state.backorders,
        )

        state.on_hand -= qty
        state.backorders -= qty

        if abs(
            state.on_hand
        ) < 1e-9:
            state.on_hand = 0.0

        if abs(
            state.backorders
        ) < 1e-9:
            state.backorders = 0.0

        self._log_inventory_event(
            event_type="BACKORDER_FULFILLMENT",
            state=state,
            region=None,
            quantity=qty,
            requested_qty=None,
            fulfilled_qty=qty,
            unfulfilled_qty=None,
            inventory_before=inventory_before,
            source=source,
            notes=(
                "Backorder fulfilled after replenishment. "
                "The original stockout remains logged."
            ),
            primary_hub=state.hub_id,
            fallback_flag=False,
        )

        # A Manila backorder fulfillment consumes the received import stock.
        # Do not create another supplier order here: the original customer
        # demand already created the replacement order when it arrived.

    # ------------------------------------------------------------------
    # Scheduling / run
    # ------------------------------------------------------------------

    def schedule_all_demand(self) -> None:
        for _, row in self.demand.iterrows():
            delay_days = (
                pd.Timestamp(
                    row["Forecast_Week"]
                )
                - self.start_date
            ).days

            self.env.process(
                self.demand_event(
                    delay_days=delay_days,
                    product_id=str(
                        row["Product_ID"]
                    ).strip(),
                    region=_clean(
                        row["Region"]
                    ),
                    quantity=float(
                        row[
                            "Regional_Forecast_Qty"
                        ]
                    ),
                )
            )

    def schedule_inventory_reviews(
        self,
    ) -> None:
        if self.scenario != DECENTRALIZED:
            return

        for state in self.inventory.values():
            if (
                state.hub_id
                in ACTIVE_SATELLITES
                and state.required_policy_flag
                and (
                    state.policy_type
                    == "PERIODIC_REVIEW_TARGET_COVERAGE"
                )
            ):
                self.env.process(
                    self._monthly_review_loop(
                        state
                    )
                )

    def run(
        self,
    ) -> tuple[
        pd.DataFrame,
        pd.DataFrame,
    ]:
        self.schedule_all_demand()
        self.schedule_inventory_reviews()

        self.env.run()

        events = self.logger.to_frame()

        rows = []

        for state in self.inventory.values():
            row = asdict(state)
            row[
                "inventory_position"
            ] = state.inventory_position
            rows.append(row)

        snapshot = pd.DataFrame(
            rows
        )

        if not snapshot.empty:
            snapshot = snapshot.rename(
                columns={
                    "scenario": "Scenario",
                    "product_id": "Product_ID",
                    "hub_id": "Hub_ID",
                    "on_hand": "Final_On_Hand",
                    "on_order": "Final_On_Order",
                    "backorders": "Final_Backorders",
                    "policy_type": "Policy_Type",
                    "policy_notation": "Policy_Notation",
                    "policy_source": "Policy_Source",
                    "replenishment_source": "Replenishment_Source",
                    "replenishment_trigger": "Replenishment_Trigger",
                    "replenishment_order_logic": "Replenishment_Order_Logic",
                    "replenishment_lead_time_days":
                        "Replenishment_Lead_Time_Days",
                    "lead_time_source": "Lead_Time_Source",
                    "transport_mode_basis": "Transport_Mode_Basis",
                    "review_cycle_days": "Review_Cycle_Days",
                    "target_coverage_days": "Target_Coverage_Days",
                    "reorder_point_s": "Reorder_Point_s",
                    "order_up_to_s": "Order_Up_To_S",
                    "satellite_eligible_flag": "Satellite_Eligible_Flag",
                    "required_policy_flag": "Required_Policy_Flag",
                    "policy_status": "Policy_Status",
                    "inventory_position": "Final_Inventory_Position",
                }
            )

            snapshot = snapshot.sort_values(
                [
                    "Hub_ID",
                    "Product_ID",
                ]
            ).reset_index(drop=True)

        return events, snapshot
