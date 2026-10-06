"""Preserve governed assumptions independently of generated pipeline defaults."""
from pathlib import Path

import pandas as pd

REQUIRED = {'Parameter', 'Value', 'Unit', 'Source', 'Status', 'Applied_Flag'}
GOVERNED_STATUSES = {
    'PROPOSED_PENDING_ADVISER_APPROVAL', 'APPROVED', 'CLIENT_PROVIDED',
    'ADVISER_APPROVED', 'APPROVED_OVERRIDE', 'MEDTEK_APPROVED',
}
GOVERNED_SOURCES = {'CAPSTONE_PROPOSED_ASSUMPTION', 'ADVISER_APPROVED', 'USER_PROVIDED', 'USER_APPROVED'}
TRUE = {'TRUE', '1', '1.0', 'YES', 'Y', 'T'}
FALSE = {'FALSE', '0', '0.0', 'NO', 'N', 'F'}


class AssumptionRegisterError(ValueError):
    pass


def _validated(frame, label):
    if not REQUIRED.issubset(frame.columns):
        raise AssumptionRegisterError(f'{label} assumption register has missing required columns.')
    frame = frame.copy()
    frame['Parameter'] = frame.Parameter.astype('string').str.strip()
    if frame.Parameter.isna().any() or frame.Parameter.eq('').any() or frame.Parameter.duplicated().any():
        raise AssumptionRegisterError(f'{label} assumption register has blank or duplicate Parameter rows.')
    flags = frame.Applied_Flag.astype(str).str.strip().str.upper()
    if not flags.isin(TRUE | FALSE).all():
        raise AssumptionRegisterError(f'{label} assumption register has malformed Applied_Flag values.')
    return frame


def read_existing_register(path: Path):
    if not path.exists():
        return None
    try:
        return _validated(pd.read_csv(path, low_memory=False), 'Existing')
    except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeError) as exc:
        raise AssumptionRegisterError('Existing assumption register is unreadable; regeneration stopped before overwrite.') from exc


def merge_governed_assumptions(existing, generated):
    """Preserve whole governed rows, including source/status/flag/notes.

    Explicit supersession requires a newer numeric Governance_Revision, an
    approved/client authoritative incoming status, and Supersedes_Existing_Flag.
    Approval/application changes are never inferred: false->true or proposed->
    approved transitions are rejected and require a separate governance edit.
    Unknown existing governed parameters are retained, not dropped by defaults.
    """
    generated = _validated(generated, 'Generated')
    if existing is None:
        return generated
    existing = _validated(existing, 'Existing')
    columns = list(dict.fromkeys([*generated.columns, *existing.columns]))
    result = generated.reindex(columns=columns).set_index('Parameter').astype(object)
    for _, row in existing.iterrows():
        status = str(row.Status).strip().upper()
        source = str(row.Source).strip().upper()
        governed = (status in GOVERNED_STATUSES or source in GOVERNED_SOURCES
                    or str(row.get('Governance_Managed_Flag', '')).strip().upper() in TRUE)
        if not governed:
            continue
        key = row.Parameter
        if key in result.index:
            candidate = result.loc[key]
            old_revision = pd.to_numeric(row.get('Governance_Revision'), errors='coerce')
            new_revision = pd.to_numeric(candidate.get('Governance_Revision'), errors='coerce')
            supersedes = str(candidate.get('Supersedes_Existing_Flag', '')).strip().upper() in TRUE
            authoritative = str(candidate.Status).strip().upper() in (GOVERNED_STATUSES - {'PROPOSED_PENDING_ADVISER_APPROVAL'})
            if supersedes and authoritative and pd.notna(old_revision) and pd.notna(new_revision) and new_revision > old_revision:
                was_applied = str(row.Applied_Flag).strip().upper() in TRUE
                now_applied = str(candidate.Applied_Flag).strip().upper() in TRUE
                if (not was_applied and now_applied) or (status.startswith('PROPOSED') and not str(candidate.Status).upper().startswith('PROPOSED')):
                    raise AssumptionRegisterError(f'Explicit governance approval/application is required before replacing {key}.')
                continue
        result.loc[key] = row.reindex(columns).drop(labels='Parameter')
    return _validated(result.reset_index(), 'Merged')
