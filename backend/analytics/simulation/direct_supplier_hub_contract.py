"""Phase 2A evidence contract only: no I/O, costing, scheduling or activation.

Deliberately not called by the operational builder, runner or engine. Reports use
the existing validation schema, but contract completeness is never run readiness.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math

import pandas as pd

from analytics.simulation.validation import ACTIVE_LOGISTICS_HUBS, ValidationCheck


CAPSTONE_SCOPE_REFERENCE = "CAPSTONE_SCOPE_CLARIFICATION_2026_10_19"
TOPOLOGY = "SUPPLIER_DIRECT_TO_HUB"
SCENARIO_ID = "PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB"
APPROVED = {"APPROVED", "CLIENT_APPROVED", "MEDTEK_APPROVED", "ADVISER_APPROVED"}
FALSE = {"FALSE", "0", "0.0", "NO", "N", "F"}
REPORT_COLUMNS = ("Check_ID", "Category", "Severity", "Status", "Details")
CONFIG_COLUMNS = (
    "Scenario_ID", "Topology", "Active_Flag", "Receiving_Hubs_JSON",
    "Client_Approval_Status", "Client_Approval_Reference", "Client_Approved_By",
    "Adviser_Approval_Status", "Adviser_Approval_Reference", "Adviser_Approved_By",
    "Approval_Scope_Reference",
)
LANE_COLUMNS = (
    "Lane_ID", "Topology", "Origin_Type", "Supplier_ID", "Supplier_Origin_ID",
    "Receiving_Hub", "Eligible_Product_IDs_JSON", "Eligible_Product_Groups_JSON",
    "Transport_Mode", "Shipment_Basis", "Consolidation_Basis",
    "Chargeable_Quantity_Basis", "Freight_Rate", "Freight_Currency",
    "Freight_Rate_Unit", "Freight_Calculation_Basis", "Cost_Reference_Class",
    "Supplier_Processing_Days", "Transport_Days", "Customs_Days",
    "Zero_Lead_Time_Evidence", "Duties_Boundary", "Duties_Cost",
    "Duties_Evidence", "Brokerage_Boundary", "Brokerage_Cost", "Brokerage_Evidence",
    "Receiving_Boundary", "Receiving_Cost", "Receiving_Evidence",
    "Boundary_Cost_Basis", "Landed_Cost_Overlap_Review_Reference",
    "Evidence_Source", "Approval_Status", "Approval_Reference", "Approved_By",
    "Assumption_Parameters_JSON",
)
SUPPLIER_COLUMNS = ("Supplier_ID", "Supplier_Origin_ID", "Origin_Description")
GROUP_COLUMNS = ("Product_Group_ID", "Product_ID")
ASSUMPTION_COLUMNS = (
    "Parameter", "Value", "Unit", "Source", "Status", "Applied_Flag",
    "Approval_Reference", "Approved_By",
)
BOUNDARIES = {"SEPARATE", "INCLUDED_IN_FREIGHT", "INCLUDED_IN_PRODUCT_COST", "NOT_APPLICABLE"}


@dataclass(frozen=True)
class DirectHubContractResult:
    checks: tuple[ValidationCheck, ...]

    @property
    def report(self) -> pd.DataFrame:
        return pd.DataFrame([check.as_dict() for check in self.checks], columns=REPORT_COLUMNS)

    @property
    def contract_status(self) -> str:
        return "NOT_READY" if any(check.status == "FAIL" for check in self.checks) else "COMPLETE"

    @property
    def topology_status(self) -> str:
        return "INACTIVE"

    @property
    def operational_status(self) -> str:
        return "NOT_READY"

    @property
    def activation_blockers(self) -> tuple[str, ...]:
        return (
            "PHASE_2A_OPERATIONAL_IMPLEMENTATION_REQUIRED: contract validation cannot activate simulation.",
            "STRICT_TLC_RESOURCE_UTILIZATION_FINAL_RECOMMENDATION: NOT_READY; separate validation required.",
        )


def draft_topology_config() -> pd.DataFrame:
    """Return a new inactive proposal; no destinations, approvals or data inferred."""
    row = dict.fromkeys(CONFIG_COLUMNS)
    row.update(Scenario_ID=SCENARIO_ID, Topology=TOPOLOGY, Active_Flag=False,
               Receiving_Hubs_JSON="[]", Client_Approval_Status="PROPOSED_PENDING_APPROVAL",
               Adviser_Approval_Status="PROPOSED_PENDING_APPROVAL")
    return pd.DataFrame([row], columns=CONFIG_COLUMNS)


def empty_inbound_lanes() -> pd.DataFrame:
    return pd.DataFrame(columns=LANE_COLUMNS)


def _text(value: object) -> str:
    if not pd.api.types.is_scalar(value):
        return ""
    return "" if value is None or pd.isna(value) else str(value).strip()


def _false(value: object) -> bool:
    return _text(value).upper() in FALSE


def _number(value: object) -> float | None:
    if isinstance(value, bool) or _text(value).upper() in {"TRUE", "FALSE"}:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _ids(value: object) -> list[str] | None:
    try:
        items = json.loads(_text(value))
    except (TypeError, ValueError):
        return None
    if not isinstance(items, list) or any(not isinstance(item, str) or not item.strip() for item in items):
        return None
    items = [item.strip() for item in items]
    return items if len(set(items)) == len(items) else None


def validate_direct_supplier_hub_contract(
    config: pd.DataFrame,
    lanes: pd.DataFrame,
    *,
    supplier_origins: pd.DataFrame,
    product_master: pd.DataFrame,
    product_groups: pd.DataFrame | None = None,
    assumption_register: pd.DataFrame | None = None,
) -> DirectHubContractResult:
    """Validate supplied proposal frames without mutation or production reads.

    IDs are exact/case-sensitive. Product groups are explicit membership rows,
    never inferred from product names. Approved referenced assumptions must stay
    unapplied in this phase. A COMPLETE contract is still INACTIVE/NOT_READY.
    """
    checks: list[ValidationCheck] = []

    def check(code: str, passed: bool, detail: str) -> None:
        checks.append(ValidationCheck(code, "DIRECT_SUPPLIER_HUB_CONTRACT", "BLOCKER",
                                      "PASS" if passed else "FAIL", detail))

    def schema(frame: pd.DataFrame | None, columns: tuple[str, ...], label: str) -> bool:
        missing = sorted(set(columns) - set(frame.columns if frame is not None else ()))
        check(f"{label}_COLUMNS", not missing, f"{label} missing columns: {', '.join(missing) or 'none'}.")
        return not missing

    def unique(frame: pd.DataFrame, columns: list[str], label: str) -> bool:
        keys = frame[columns].map(_text)
        valid = not keys.eq("").any().any() and not keys.duplicated().any()
        check(f"{label}_KEYS", valid, f"{label} keys must be nonblank and unique: {', '.join(columns)}.")
        return valid

    established = (len(config) == 1 and "Scenario_Basis_Reference" in config
                   and _text(config.iloc[0].Scenario_Basis_Reference) == CAPSTONE_SCOPE_REFERENCE)
    config_fields = ("Scenario_ID", "Topology", "Active_Flag", "Receiving_Hubs_JSON", "Scenario_Basis_Reference") if established else CONFIG_COLUMNS
    config_ok = schema(config, config_fields, "CONFIG")
    if established:
        # An established study requirement is not a fabricated approval record.
        # Full freight, boundary, lane/product and assumption checks below stay.
        config = config.reindex(columns=list(dict.fromkeys([*config.columns, *CONFIG_COLUMNS])))
    lanes_ok = schema(lanes, LANE_COLUMNS, "LANES")
    suppliers_ok = schema(supplier_origins, SUPPLIER_COLUMNS, "SUPPLIER_ORIGINS")
    products_ok = schema(product_master, ("Product_ID", "Simulation_Use"), "PRODUCT_MASTER")
    check("CONFIG_SINGLE_PROPOSAL", len(config) == 1, "Exactly one separately identified proposal is required.")
    check("LANES_REQUIRED", not lanes.empty, "Explicit supplier inbound lanes are required; no transfer-rate fallback.")
    hubs: list[str] | None = None
    if config_ok and len(config) == 1:
        proposal = config.iloc[0].map(_text)
        check("PROPOSAL_IDENTITY", proposal.Scenario_ID == SCENARIO_ID and proposal.Topology == TOPOLOGY,
              "Use the separate proposed scenario ID and SUPPLIER_DIRECT_TO_HUB topology.")
        check("ACTIVATION_FORBIDDEN_PHASE_2A", _false(proposal.Active_Flag),
              "Active_Flag must be explicitly false; Phase 2A cannot activate operational simulation.")
        hubs = _ids(proposal.Receiving_Hubs_JSON)
        check("DESIGNATED_RECEIVING_HUBS", hubs is not None and "MANILA" in hubs
              and bool(set(hubs) - {"MANILA"}) and set(hubs).issubset(ACTIVE_LOGISTICS_HUBS),
              "Declare Manila plus designated active regional hubs; no non-moving or unknown locations.")
        for role in ("Client", "Adviser"):
            check(f"{role.upper()}_TOPOLOGY_APPROVAL",
                  established or (proposal[f"{role}_Approval_Status"] == "APPROVED"
                  and bool(_text(proposal[f"{role}_Approval_Reference"]))
                  and bool(_text(proposal[f"{role}_Approved_By"]))),
                  "Established client-defined capstone scope is sufficient for topology; all input/cost evidence gates remain."
                  if established else f"Explicit {role.lower()} approval, approver and evidence reference are required for this proposal.")
        check("APPROVAL_SCOPE", established or bool(_text(proposal.Approval_Scope_Reference)),
              "Approval scope must identify this topology/version, lanes, products and policies; Manila-first approval is insufficient.")

    origin_keys: set[tuple[str, str]] = set()
    if suppliers_ok:
        unique(supplier_origins, ["Supplier_ID", "Supplier_Origin_ID"], "SUPPLIER_ORIGINS")
        check("ORIGIN_DESCRIPTIONS", not supplier_origins.empty
              and supplier_origins.Origin_Description.map(_text).ne("").all(),
              "Supplier origins require explicit physical origin descriptions.")
        origin_keys = set(zip(supplier_origins.Supplier_ID.map(_text), supplier_origins.Supplier_Origin_ID.map(_text)))
    known_products: set[str] = set()
    if products_ok:
        unique(product_master, ["Product_ID"], "PRODUCT_MASTER")
        known_products = set(product_master.loc[product_master.Simulation_Use.eq("INCLUDE_PHYSICAL_SIM"), "Product_ID"].map(_text))

    groups: dict[str, set[str]] = {}
    if product_groups is not None and schema(product_groups, GROUP_COLUMNS, "PRODUCT_GROUPS"):
        unique(product_groups, ["Product_Group_ID", "Product_ID"], "PRODUCT_GROUPS")
        for _, row in product_groups.iterrows():
            group, product = _text(row.Product_Group_ID), _text(row.Product_ID)
            check(f"GROUP_PRODUCT:{group}:{product}", product in known_products,
                  "Every group member must reference an eligible physical product.")
            groups.setdefault(group, set()).add(product)

    assumptions: dict[str, pd.Series] = {}
    if assumption_register is not None and schema(assumption_register, ASSUMPTION_COLUMNS, "ASSUMPTIONS"):
        unique(assumption_register, ["Parameter"], "ASSUMPTIONS")
        assumptions = {_text(row.Parameter): row.map(_text) for _, row in assumption_register.iterrows()}

    covered_hubs: set[str] = set()
    resolved_lanes: list[tuple[str, str, str, str, set[str]]] = []
    if lanes_ok:
        unique(lanes, ["Lane_ID"], "LANES")
        required_text = (
            "Shipment_Basis", "Consolidation_Basis", "Chargeable_Quantity_Basis",
            "Freight_Calculation_Basis", "Boundary_Cost_Basis",
            "Landed_Cost_Overlap_Review_Reference", "Evidence_Source",
            "Approval_Reference", "Approved_By",
        )
        for _, lane in lanes.iterrows():
            lane = lane.map(_text)
            lane_id = _text(lane.Lane_ID)

            def lane_check(code: str, passed: bool, detail: str) -> None:
                check(f"LANE:{lane_id}:{code}", passed, detail)

            for field in required_text:
                lane_check(f"REQUIRED_{field}", bool(_text(lane[field])), f"{field} requires explicit evidence or a documented basis.")
            lane_check("TOPOLOGY", lane.Topology == TOPOLOGY and lane.Origin_Type == "SUPPLIER",
                       "Lane must describe a supplier-origin movement in the proposed direct topology.")
            lane_check("SUPPLIER_ORIGIN", (_text(lane.Supplier_ID), _text(lane.Supplier_Origin_ID)) in origin_keys,
                       "Supplier/origin pair must exist in the supplied origin reference.")
            hub = _text(lane.Receiving_Hub)
            lane_check("RECEIVING_HUB", hub in ACTIVE_LOGISTICS_HUBS and hubs is not None and hub in hubs,
                       "Receiving hub must be active and explicitly designated in this proposal.")
            covered_hubs.add(hub)
            lane_check("MODE", lane.Transport_Mode in {"AIR", "SEA", "LAND"}, "Explicit AIR, SEA or LAND mode is required.")
            selected = _ids(lane.Eligible_Product_IDs_JSON)
            selected_groups = _ids(lane.Eligible_Product_Groups_JSON)
            references_valid = selected is not None and selected_groups is not None
            lane_check("PRODUCT_SELECTION", references_valid and bool(selected or selected_groups),
                       "Provide nonempty product/group eligibility using JSON string arrays; no wildcard or inferred eligibility.")
            resolved = set(selected or [])
            for group in selected_groups or []:
                lane_check(f"GROUP_REFERENCE:{group}", group in groups, "Referenced product group must have supplied membership.")
                resolved.update(groups.get(group, set()))
            lane_check("PRODUCT_REFERENCES", bool(resolved) and resolved.issubset(known_products),
                       "All selected products must exist and be eligible for physical simulation.")
            resolved_lanes.append((_text(lane.Supplier_ID), _text(lane.Supplier_Origin_ID), hub,
                                   _text(lane.Transport_Mode), resolved))
            lane_check("FREIGHT_RATE", (_number(lane.Freight_Rate) or 0) > 0,
                       "Freight_Rate must be explicit, finite and positive; missing/zero/transfer rates cannot be substituted.")
            currency = _text(lane.Freight_Currency)
            lane_check("FREIGHT_CURRENCY", len(currency) == 3 and currency.isascii() and currency.isalpha() and currency.isupper(),
                       "Use an explicit three-letter uppercase currency code; FX conversion is outside Phase 2A.")
            lane_check("FREIGHT_UNIT", lane.Freight_Rate_Unit in {"PER_SHIPMENT", "PER_KG", "PER_CBM", "PER_CONTAINER"},
                       "Declare the rate unit and separately document minimums, thresholds, taxes and consolidation.")
            evidence_key = _text(lane.Evidence_Source).upper().replace("-", "_").replace(" ", "_")
            lane_check("SUPPLIER_FREIGHT_EVIDENCE", lane.Cost_Reference_Class == "SUPPLIER_INBOUND_LANE"
                       and not any(term in evidence_key for term in ("STOCK_TRANSFER", "STOCKTRANSFER", "MANILA_TO_SATELLITE", "ROUTE_PARAMETER_MASTER")),
                       "Supplier freight needs dedicated inbound-lane evidence; stock-transfer references are inadmissible.")
            for field in ("Supplier_Processing_Days", "Transport_Days", "Customs_Days"):
                value = _number(lane[field])
                valid = value is not None and (value > 0 if field == "Transport_Days" else value >= 0)
                lane_check(field, valid, f"{field} must be explicitly finite and {'positive' if field == 'Transport_Days' else 'nonnegative'} in days.")
                if value == 0:
                    lane_check(f"{field}_ZERO_EVIDENCE", bool(_text(lane.Zero_Lead_Time_Evidence)),
                               "An explicit zero processing/customs duration needs evidence; blanks never become zero.")
            for component in ("Duties", "Brokerage", "Receiving"):
                boundary = _text(lane[f"{component}_Boundary"])
                value = _number(lane[f"{component}_Cost"])
                lane_check(f"{component}_BOUNDARY", boundary in BOUNDARIES,
                           "Declare SEPARATE, INCLUDED_IN_FREIGHT, INCLUDED_IN_PRODUCT_COST or NOT_APPLICABLE.")
                lane_check(f"{component}_EVIDENCE", bool(_text(lane[f"{component}_Evidence"])),
                           "Document this component's boundary, including the reason for any zero/non-applicability.")
                lane_check(f"{component}_COST", value is not None and value >= 0 if boundary == "SEPARATE"
                           else not _text(lane[f"{component}_Cost"]),
                           "Separate costs require explicit finite nonnegative amounts; included/not-applicable costs must be blank to avoid double counting.")
            lane_check("APPROVAL", lane.Approval_Status in APPROVED,
                       "Lane evidence must be explicitly approved; provided/proposed/pending is insufficient.")
            parameters = _ids(lane.Assumption_Parameters_JSON)
            lane_check("ASSUMPTION_LIST", parameters is not None,
                       "List every relied-upon assumption by exact Parameter in a JSON array; [] explicitly means none.")
            for parameter in parameters or []:
                assumption = assumptions.get(parameter)
                valid = assumption is not None and assumption.Status in APPROVED and _false(assumption.Applied_Flag)
                if assumption is not None:
                    valid = valid and all(_text(assumption[field]) for field in ("Value", "Unit", "Source", "Approval_Reference", "Approved_By"))
                lane_check(f"ASSUMPTION:{parameter}", bool(valid),
                           "Referenced assumption must exist, have explicit approval/source/value/unit, and remain unapplied in Phase 2A.")
        for index, (supplier, origin, hub, mode, products) in enumerate(resolved_lanes):
            for prior, other in enumerate(resolved_lanes[:index]):
                check(f"LANE_OVERLAP:{index}:{prior}", (supplier, origin, hub, mode) != other[:4] or not products.intersection(other[4]),
                      "Overlapping supplier/origin/hub/mode/product lanes are ambiguous; define a single shipment basis before proceeding.")
    if hubs is not None:
        check("DESIGNATED_HUB_LANE_COVERAGE", set(hubs).issubset(covered_hubs),
              "Every designated destination, including Manila, needs explicit inbound-lane evidence.")
    return DirectHubContractResult(tuple(checks))
