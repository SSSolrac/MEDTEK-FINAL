import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from run_authenticated_api import configured_bind


def test_container_bind_defaults_are_portable():
    with patch.dict(os.environ, {}, clear=True):
        assert configured_bind() == ("0.0.0.0", 8000)


def test_container_bind_is_environment_configurable():
    with patch.dict(os.environ, {"MEDTEK_API_HOST": "127.0.0.1", "MEDTEK_API_PORT": "8123"}, clear=True):
        assert configured_bind() == ("127.0.0.1", 8123)


@pytest.mark.parametrize("host,port", [("not-an-ip", "8000"), ("0.0.0.0", "0"), ("0.0.0.0", "90000"), ("0.0.0.0", "eight")])
def test_container_bind_rejects_invalid_configuration(host, port):
    with patch.dict(os.environ, {"MEDTEK_API_HOST": host, "MEDTEK_API_PORT": port}, clear=True):
        with pytest.raises(RuntimeError):
            configured_bind()
