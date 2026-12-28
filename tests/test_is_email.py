"""Regression tests for utils.is_email()."""

import pytest

from libs.utils import is_email


@pytest.mark.parametrize(
    "addr",
    [
        "user@example.com",
        "User@Example.COM",
        "user+tag@sub.example.com",
        "user*name@example.com",
        "user%name@example.com",
        "%user@example.com",
        "user%@example.com",
        "user/lists/abc@example.com",
        "user@xn--bcher-kva.example.com",
        "user@example.xn--fiqs8s",
        "user@example.com.",  # Postfix removes a single trailing domain dot
    ],
)
def test_is_email_accepts_valid_address(addr):
    assert is_email(addr) is True


@pytest.mark.parametrize(
    "addr",
    [
        "user@example..com",
        "user@-example.com",
        "user@example.-com",
        "user@example.com-",
        "user@_example.com",
        "user@exa_mple.com",
        "user@example_.com",
        "user@example.com_",
        "用户@example.com",
        "user@example.com>",
        "user@example.com@evil.com",
        "user@example.com\nBcc:x@y.com",
        " user@example.com ",
        "user@example.com\n",
        "user@example.com..",
        "user@example.com.\n",
        " user@example.com. ",
    ],
)
def test_is_email_preserves_legacy_acceptance(addr):
    assert is_email(addr) is True


@pytest.mark.parametrize(
    "addr",
    [
        "",
        "user@localhost",
        "user@example._com",
        "user@example.c_m",
        "user@exam%ple.com",
        "user!name@example.com",
        "user^name@example.com",
        "user(name)@example.com",
        "user name@example.com",
    ],
)
def test_is_email_rejects_invalid_address(addr):
    assert is_email(addr) is False
