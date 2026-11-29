"""Install a new private proposal revision without running any supplied scripts."""
import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile, BadZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from services.exploratory_tlc import calculate_exploratory, sha, SCENARIOS, load_json
from tools.exploratory_inputs import require_file


def install(archive, cache, exposure, destination, version, *, sensitivity_evidence=None, reference_inputs=None):
    archive, cache, exposure, destination = map(Path, (archive, cache, exposure, destination))
    if destination.exists():
        raise ValueError('Destination exists; preserve edits and choose a new revision directory')
    archive=require_file(archive, 'Authorized proposal archive (--archive)')
    cache=cache.expanduser().resolve()
    exposure=require_file(exposure, 'Reconciled exposure CSV (--exposure)')
    for name in ['paired_summary.json','paired_result.json']:
        require_file(cache/name, 'Frozen cache (--cache)')
    sensitivity={}
    if sensitivity_evidence is not None:
        evidence=Path(sensitivity_evidence).expanduser().resolve()
        paths=[require_file(evidence/(scenario+'_event_reconciliation.json'), 'Sensitivity delivery evidence (--sensitivity-evidence)') for scenario in SCENARIOS]
        for path in paths:
            count=load_json(path).get('Event_Count')
            if isinstance(count,bool) or not isinstance(count,int) or count<=0:
                raise ValueError('Sensitivity delivery evidence requires a positive integer Event_Count: '+path.name)
        sensitivity=dict(archive=str(archive),delivery_evidence_dir=str(evidence),
                         delivery_sha256={path.name:sha(path) for path in paths})
    if reference_inputs is not None:
        reference_inputs=Path(reference_inputs).expanduser().resolve()
        calculate_exploratory(reference_inputs)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        stage = Path(tmp)/'proposal';stage.mkdir()
        # Only inert calculation inputs/provenance are installed; archive code is never executed.
        names = ['proposed_inputs/'+name for name in ['component_costs.csv', 'holding_assumption.json',
            'missing_valuation_overrides.csv', 'resource_assumptions.csv', 'normalization_proposal.json']]
        names += ['sources/MedTek_Valuation_Review_Prefilled_UNAPPROVED.csv', 'sources/MedTek_Cost_References.zip',
                  'PROPOSAL_ASSUMPTIONS.json', 'Proposed_12_Component_Derivations.csv', 'Proposed_36_Product_Prices.csv',
                  'Proposed_Hub_Cost_Build.csv']
        with ZipFile(archive) as z:
            for name in names:
                p=stage/name;p.parent.mkdir(parents=True,exist_ok=True)
                if reference_inputs is not None:
                    p.symlink_to(require_file(reference_inputs/name, 'Referenced private installation input'))
                else:
                    try:p.write_bytes(z.read('MedTek_Proposed_Complete_TLC/'+name))
                    except KeyError:raise ValueError('Proposal archive lacks required input '+name+'; obtain the complete authorized archive') from None
            if sensitivity:
                for name in ['PROPOSED_OFFLINE_TLC_PREVIEW.json','PROPOSED_COST_SENSITIVITY.csv']:
                    if 'MedTek_Proposed_Complete_TLC/'+name not in z.namelist():
                        raise ValueError('Proposal archive lacks sensitivity input '+name)
        frozen=stage/'frozen';frozen.mkdir()
        for name in ['paired_summary.json','paired_result.json']:
            if reference_inputs is not None:(frozen/name).symlink_to(cache/name)
            else:shutil.copy2(cache/name,frozen/name)
        if reference_inputs is not None:(frozen/'valuation_exposure_readiness.csv').symlink_to(exposure)
        else:shutil.copy2(exposure,frozen/'valuation_exposure_readiness.csv')
        manifest=dict(version=version,status='PROPOSED_UNAPPROVED',source_package=archive.name,
            source_package_sha256=sha(archive),frozen_sha256={p.name:sha(p) for p in frozen.iterdir()},
            calculation_inputs='proposed_inputs; sources/MedTek_Valuation_Review_Prefilled_UNAPPROVED.csv',
            notes='Initial derivation files are provenance only. Runtime uses proposed_inputs; never run an archive regeneration script over reviewed edits.')
        if sensitivity:manifest['sensitivity_inputs']=sensitivity
        (stage/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
        calculate_exploratory(stage)
        stage.rename(destination)
    return destination


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for field in ['archive','cache','exposure','destination']:p.add_argument('--'+field,type=Path,required=True)
    p.add_argument('--version',required=True)
    p.add_argument('--sensitivity-evidence',type=Path,help='External directory containing both scenario event reconciliation JSON files')
    p.add_argument('--reference-inputs',type=Path,help='Reference an existing private installation instead of copying its confidential input/evidence files; requires symlink support')
    a=p.parse_args()
    try:print(install(a.archive,a.cache,a.exposure,a.destination,a.version,
                      sensitivity_evidence=a.sensitivity_evidence,reference_inputs=a.reference_inputs))
    except (OSError, ValueError, KeyError, TypeError, BadZipFile) as error:
        p.exit(2, 'Proposal installation failed: '+str(error)+'\n')
