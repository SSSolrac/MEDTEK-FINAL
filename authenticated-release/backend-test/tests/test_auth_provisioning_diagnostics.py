import httpx
import pytest

from ops.provision_local_auth_user import (
    ProvisioningFailure,
    _verify_existing_user,
    configure_local_allowlist,
)
from ops.verify_authenticated_api_parity import safe_auth_error_code


def test_rejected_password_login_reports_only_safe_stage_and_status():
    response_body = {
        "error_code": "invalid_credentials",
        "error_description": "sensitive response text must not be logged",
        "marker": "must-not-be-logged",
    }
    transport = httpx.MockTransport(
        lambda request: httpx.Response(400, json=response_body)
    )

    with pytest.raises(ProvisioningFailure) as raised:
        _verify_existing_user(
            "developer@example.invalid",
            "not-a-real-password",
            "sb_publishable_test_only",
            http_transport=transport,
        )

    assert raised.value.stage == "password sign-in"
    assert raised.value.result == "HTTP 400 code=invalid_credentials"
    assert "sensitive response text" not in str(raised.value)
    assert "must-not-be-logged" not in str(raised.value)


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"code": "SUPABASE_CREDENTIAL_REJECTED", "message": "private text"}, "SUPABASE_CREDENTIAL_REJECTED"),
        ({"code": "MEDTEK_ACCESS_DENIED", "message": "private text"}, "MEDTEK_ACCESS_DENIED"),
        ({"code": "private text with spaces"}, "unclassified"),
        ({"error": "invalid_credentials"}, "unclassified"),
    ],
)
def test_parity_helper_reports_only_allowlisted_shaped_auth_codes(body, expected):
    response = httpx.Response(401, json=body)
    assert safe_auth_error_code(response) == expected
    assert "private text" not in safe_auth_error_code(response)


def test_local_allowlist_replaces_stale_loopback_ports_and_preserves_other_origins(
    tmp_path, monkeypatch
):
    import ops.provision_local_auth_user as provisioner

    uid = "0c0a7a1c-5515-404c-9114-29e7a9be60be"
    auth_env = tmp_path / ".env.auth"
    auth_env.write_text(
        "\n".join(
            [
                f"SUPABASE_URL={provisioner.PROJECT_URL}",
                "SUPABASE_PUBLISHABLE_KEY=sb_publishable_old_test_value",
                f"MEDTEK_AUTH_APPROVED_USER_IDS={uid}",
                "MEDTEK_AUTH_ALLOWED_ORIGINS=http://127.0.0.1:5173,http://localhost:5173,https://team.example",
                "MEDTEK_AUTH_COOKIE_SECURE=true",
                "",
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(provisioner, "AUTH_ENV", auth_env)

    configure_local_allowlist(uid, "sb_publishable_test_only")

    result = auth_env.read_text(encoding="utf-8")
    assert "MEDTEK_AUTH_ALLOWED_ORIGINS=https://team.example,http://127.0.0.1:5174,http://localhost:5174" in result
    assert ":5173" not in result
