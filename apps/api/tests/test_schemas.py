import pytest
from pydantic import ValidationError

from app.accounts.schemas import AccountCreate

VALID = {"email": "Ada@Example.com", "password": "correct horse battery", "display_name": " Ada "}


def test_normalizes_email_and_name() -> None:
    account = AccountCreate(**VALID)
    assert account.email == "ada@example.com"
    assert account.display_name == "Ada"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("email", "not-an-email"),
        ("password", "short"),
        ("password", "x" * 129),
        ("display_name", "   "),
        ("display_name", "x" * 81),
    ],
)
def test_rejects_invalid(field: str, value: str) -> None:
    with pytest.raises(ValidationError):
        AccountCreate(**{**VALID, field: value})
