"""Resolve private proposal configuration without assuming a worktree layout."""
import os
import unittest
from pathlib import Path
from dotenv import load_dotenv
from services import exploratory_tlc as tlc

BACKEND = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND / '.env')


def proposal_directory(source=None):
    return Path(source or os.environ.get('MEDTEK_EXPLORATORY_INPUT_DIR') or
                BACKEND / 'data/exploratory_decision/versions/proposed-v1').expanduser().resolve()


def require_file(path, purpose):
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f'{purpose} not found: {path}. Supply the documented path or install a complete private revision.')
    return path


def test_proposal_directory():
    """Only an unconfigured checkout may skip; broken explicit configuration fails."""
    root = proposal_directory()
    if not os.environ.get('MEDTEK_EXPLORATORY_INPUT_DIR') and not (root / 'manifest.json').exists():
        raise unittest.SkipTest('Configure MEDTEK_EXPLORATORY_INPUT_DIR with an authorized installed proposal')
    require_file(root / 'manifest.json', 'Configured proposal manifest')
    result = tlc.calculate_exploratory(root)
    if result['calculation_readiness'] != 'COMPLETE_PROPOSED_COMPONENT_PROJECTION_NOT_ACCEPTED':
        raise ValueError('Configured regression proposal is incomplete; resolve its missing inputs before testing')
    return root

# This is a test setup helper, not a pytest test function.
test_proposal_directory.__test__ = False
