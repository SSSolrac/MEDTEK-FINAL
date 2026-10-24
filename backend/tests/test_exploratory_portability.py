"""Portable private-input selection and CLI validation; synthetic files only."""
import json
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from tools import exploratory_inputs as inputs
from tools import medtek_closure_audit as audit
from tools.verify_exploratory_sensitivity import Experiment


def test_explicit_missing_revision_fails_instead_of_skipping(tmp_path, monkeypatch):
    monkeypatch.setenv('MEDTEK_EXPLORATORY_INPUT_DIR', str(tmp_path/'missing'))
    with pytest.raises(FileNotFoundError, match='Configured proposal manifest'):
        inputs.test_proposal_directory()


def test_malformed_configured_manifest_fails(tmp_path, monkeypatch):
    (tmp_path/'manifest.json').write_text('{broken')
    monkeypatch.setenv('MEDTEK_EXPLORATORY_INPUT_DIR',str(tmp_path))
    with pytest.raises(json.JSONDecodeError):inputs.test_proposal_directory()


def test_other_revision_selected_without_version_name_assumption(tmp_path, monkeypatch):
    revision=tmp_path/'arbitrary-reviewed-revision';revision.mkdir()
    (revision/'manifest.json').write_text('{}')
    monkeypatch.setenv('MEDTEK_EXPLORATORY_INPUT_DIR',str(revision))
    calculate=Mock(return_value={'calculation_readiness':'COMPLETE_PROPOSED_COMPONENT_PROJECTION_NOT_ACCEPTED'})
    monkeypatch.setattr(inputs.tlc,'calculate_exploratory',calculate)
    assert inputs.test_proposal_directory()==revision
    calculate.assert_called_once_with(revision)


def test_missing_sensitivity_manifest_is_actionable(tmp_path):
    with pytest.raises(FileNotFoundError,match='Proposal manifest.*documented path'):
        Experiment(tmp_path/'missing',tmp_path/'scratch')


@pytest.mark.parametrize('kind',['missing','not_zip'])
def test_physical_cli_rejects_invalid_scenario_before_import(tmp_path,monkeypatch,kind):
    scenario=tmp_path/'scenario.zip'
    if kind=='not_zip':scenario.write_text('not a zip')
    monkeypatch.setattr(sys,'argv',['audit','--scenario-package',str(scenario),
        '--trial-runner',str(tmp_path/'runner.py'),'--output',str(tmp_path/'out'),'--exploratory-test','--validate-inputs-only'])
    with pytest.raises(SystemExit) as error:audit.main()
    assert error.value.code==2
    assert not (tmp_path/'out').exists()


def test_physical_cli_validates_arbitrary_path_without_running(tmp_path,monkeypatch,capsys):
    scenario=tmp_path/'chosen folder'/'any-name.zip';scenario.parent.mkdir()
    with zipfile.ZipFile(scenario,'w') as archive:archive.writestr('test.csv','A\n1\n')
    runner=tmp_path/'runner.py';runner.write_text('raise AssertionError("Must not import or run")')
    monkeypatch.setattr(sys,'argv',['audit','--scenario-package',str(scenario),'--trial-runner',str(runner),
        '--output',str(tmp_path/'out'),'--exploratory-test','--validate-inputs-only'])
    audit.main()
    assert 'no simulation executed' in capsys.readouterr().out
    assert not (tmp_path/'out').exists()


def test_physical_cli_passes_selected_zip_to_existing_loader(tmp_path,monkeypatch):
    scenario=tmp_path/'user-selected.zip'
    with zipfile.ZipFile(scenario,'w') as archive:archive.writestr('test.csv','A\n1\n')
    runner=tmp_path/'runner.py';runner.write_text('')
    # An isolated synthetic repository root keeps all test writes under tmp_path.
    monkeypatch.setattr(audit,'__file__',str(tmp_path/'synthetic-repo/backend/tools/audit.py'))
    class StopBeforeSimulation(Exception):pass
    loader=Mock(side_effect=StopBeforeSimulation)
    kit=SimpleNamespace(load_tables=loader)
    monkeypatch.setattr(audit.importlib.util,'spec_from_file_location',lambda *a:SimpleNamespace(loader=SimpleNamespace(exec_module=lambda module:None)))
    monkeypatch.setattr(audit.importlib.util,'module_from_spec',lambda spec:kit)
    monkeypatch.setattr(sys,'argv',['audit','--scenario-package',str(scenario),'--trial-runner',str(runner),
        '--output',str(tmp_path/'out'),'--exploratory-test'])
    with pytest.raises(StopBeforeSimulation):audit.main()
    assert loader.call_args.args[0]==scenario.resolve()
