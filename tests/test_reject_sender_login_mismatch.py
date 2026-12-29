import sqlite3

import pytest

from libs import SMTP_ACTIONS
from plugins import reject_sender_login_mismatch as plugin
import settings
from tests import utils
from tests import tdata


def test_forged_sender():
    # Test forged sender
    utils.add_domain()
    utils.add_user()

    d = {
        'sender': tdata.user,
        'recipient': 'test' + tdata.user,
    }
    s = utils.set_smtp_session(**d)
    action = utils.send_policy(s)

    assert action == SMTP_ACTIONS['reject_forged_sender']


def test_not_local_sender():
    # Test not local sender. Greylisting should be applied.
    utils.add_domain()
    utils.add_user()

    d = {
        'sender': tdata.ext_user,
        'recipient': tdata.user,
    }
    s = utils.set_smtp_session(**d)
    action = utils.send_policy(s)

    assert action == SMTP_ACTIONS['default']


def test_sender_same_as_sasl_username():
    # Test outbound: sender == sasl_username
    utils.add_domain()
    utils.add_user()

    d = {
        'sender': tdata.user,
        'sasl_username': tdata.user,
        'recipient': tdata.ext_user,
    }
    s = utils.set_smtp_session(**d)
    action = utils.send_policy(s)

    assert action == 'DUNNO'


def test_sender_not_same_as_sasl_username_1():
    # Test outbound: sender != sasl_username
    utils.add_domain()
    utils.add_user()

    d = {
        'sender': tdata.user_alias,
        'sasl_username': tdata.user,
        'recipient': tdata.ext_user,
    }
    s = utils.set_smtp_session(**d)
    action = utils.send_policy(s)

    assert action == SMTP_ACTIONS['reject_sender_login_mismatch']


def test_sender_not_same_as_sasl_username_2():
    # Test outbound: (sender != sasl_username) & (sender is alias address of sasl username)
    utils.add_domain()
    utils.add_user()
    utils.add_per_user_alias_address()

    d = {
        'sender': tdata.user_alias,
        'sasl_username': tdata.user,
        'recipient': tdata.ext_user,
    }
    s = utils.set_smtp_session(**d)
    action = utils.send_policy(s)

    assert action == 'DUNNO'


def test_send_as_user_alias():
    # Test outbound:
    #   - sender != sasl_username
    #   - sender is alias address of sasl username
    utils.add_domain()
    utils.add_alias_domain()
    utils.add_user()
    utils.add_per_user_alias_address()

    d = {
        'sender': tdata.user_alias,
        'sasl_username': tdata.user,
        'recipient': tdata.ext_user,
    }
    s = utils.set_smtp_session(**d)
    action = utils.send_policy(s)

    assert action == 'DUNNO'


def test_send_as_user_under_alias_domain():
    # Test outbound:
    #   - sender != sasl_username
    #   - sender is alias address of sasl username
    utils.add_domain()
    utils.add_alias_domain()
    utils.add_user()

    d = {
        'sender': tdata.user_in_alias_domain,
        'sasl_username': tdata.user,
        'recipient': tdata.ext_user,
    }
    s = utils.set_smtp_session(**d)
    action = utils.send_policy(s)

    assert action == 'DUNNO'


if settings.backend != 'ldap':
    def test_send_as_alias_member():
        # Test outbound:
        # - sender != sasl_username
        # - sender is member of mail alias account
        utils.add_domain()
        utils.add_alias_domain()
        utils.add_user()
        utils.add_alias()
        utils.assign_alias_member()

        d = {
            'sender': tdata.alias,
            'sasl_username': tdata.user,
            'recipient': tdata.ext_user,
        }
        s = utils.set_smtp_session(**d)
        action = utils.send_policy(s)

        assert action == 'DUNNO'


@pytest.mark.parametrize(
    "sasl_username, forwarding, expected",
    [
        ("%@example.com", "user+tag@example.com", SMTP_ACTIONS['reject_sender_login_mismatch']),
        ("user_name@example.com", "userXname+tag@example.com", SMTP_ACTIONS['reject_sender_login_mismatch']),
        ("user@example.com", "user+tag@example.com", "DUNNO"),
        ("user%@example.com", "user%+tag@example.com", "DUNNO"),
        ("user_name@example.com", "user_name+tag@example.com", "DUNNO"),
    ],
)
def test_per_user_alias_like_escapes_sasl_username(monkeypatch, sasl_username, forwarding, expected):
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE forwardings (address TEXT, forwarding TEXT, is_alias INTEGER)")
    conn.execute(
        "INSERT INTO forwardings VALUES (?, ?, 1)",
        ("alias@example.com", forwarding),
    )

    monkeypatch.setattr(plugin.settings, "backend", "mysql")
    monkeypatch.setattr(plugin, "is_strict", True)
    monkeypatch.setattr(plugin, "allow_list_member", False)
    monkeypatch.setattr(plugin, "allowed_senders", [])
    monkeypatch.setattr(
        plugin.utils,
        "execute_sql",
        lambda _conn, sql, params=None: conn.execute(sql, params or {}),
    )

    action = plugin.restriction(
        sasl_username=sasl_username,
        sasl_username_domain="example.com",
        sender_without_ext="alias@example.com",
        recipient_domain="external.com",
        client_address="192.0.2.1",
        conn_vmail=conn,
    )

    conn.close()
    assert action == expected
