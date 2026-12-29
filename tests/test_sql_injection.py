import pytest
from sqlalchemy import create_engine

from libs import greylisting as greylisting_library
from libs import utils
from libs import wblist
from libs.sql import is_local_domain
from plugins import amavisd_wblist
from plugins import greylisting


ATTACKER_VALUE = "a@b.co'; DELETE FROM sentinel; --\"\\'%"
DOMAIN_VALUE = 'not-local.example\';select"domain"from"domain"--"'


@pytest.fixture
def engine():
    engine = create_engine("sqlite:///:memory:")
    yield engine
    engine.dispose()


def test_execute_sql_binds_special_characters(engine):
    utils.execute_sql(engine, "CREATE TABLE items (value TEXT)")
    utils.execute_sql(engine, "CREATE TABLE sentinel (value TEXT)")
    utils.execute_sql(engine, "INSERT INTO sentinel VALUES (:value)", params={"value": "unchanged"})
    utils.execute_sql(engine, "INSERT INTO items VALUES (:value)", params={"value": ATTACKER_VALUE})

    row = utils.execute_sql(
        engine,
        "SELECT value FROM items WHERE value=:value",
        params={"value": ATTACKER_VALUE},
    ).fetchone()
    sentinel = utils.execute_sql(engine, "SELECT value FROM sentinel").fetchone()

    assert row[0] == ATTACKER_VALUE
    assert sentinel[0] == "unchanged"


@pytest.mark.parametrize("values", [[], ["one"], ["one", ATTACKER_VALUE, "two"]])
def test_execute_sql_expands_in_parameters(engine, values):
    utils.execute_sql(engine, "CREATE TABLE items (value TEXT)")
    for value in ["one", ATTACKER_VALUE, "two"]:
        utils.execute_sql(engine, "INSERT INTO items VALUES (:value)", params={"value": value})

    rows = utils.execute_sql(
        engine,
        "SELECT value FROM items WHERE value IN :values ORDER BY value",
        params={"values": values},
    ).fetchall()

    assert [row[0] for row in rows] == sorted(values)


def test_local_domain_binds_complete_value(engine):
    utils.execute_sql(engine, "CREATE TABLE domain (domain TEXT, active INTEGER, backupmx INTEGER)")
    utils.execute_sql(
        engine,
        "CREATE TABLE alias_domain (alias_domain TEXT, target_domain TEXT)",
    )
    utils.execute_sql(
        engine,
        "INSERT INTO domain VALUES (:domain, 1, 0)",
        params={"domain": DOMAIN_VALUE},
    )

    assert is_local_domain(engine, DOMAIN_VALUE, include_backupmx=False) is True
    assert utils.execute_sql(engine, "SELECT COUNT(*) FROM domain").fetchone()[0] == 1


def test_greylisting_tracking_binds_sender_and_updates(engine):
    utils.execute_sql(
        engine,
        """CREATE TABLE greylisting_tracking (
               sender TEXT,
               sender_domain TEXT,
               recipient TEXT,
               rcpt_domain TEXT,
               client_address TEXT,
               init_time INTEGER,
               block_expired INTEGER,
               record_expired INTEGER,
               blocked_count INTEGER,
               passed INTEGER
           )""",
    )
    params = {
        "engine_iredapd": engine,
        "sender": ATTACKER_VALUE,
        "sender_domain": DOMAIN_VALUE,
        "recipient": "user@example.com",
        "recipient_domain": "example.com",
        "client_address": "192.0.2.1",
    }

    assert greylisting._should_be_greylisted_by_tracking(**params) is True
    assert greylisting._should_be_greylisted_by_tracking(**params) is True

    row = utils.execute_sql(
        engine,
        """SELECT sender, sender_domain, blocked_count
               FROM greylisting_tracking
              WHERE sender=:sender""",
        params={"sender": ATTACKER_VALUE},
    ).fetchone()
    assert row == (ATTACKER_VALUE, DOMAIN_VALUE, 2)


def test_log_smtp_session_binds_session_fields(engine):
    utils.execute_sql(
        engine,
        """CREATE TABLE smtp_sessions (
               time TEXT,
               time_num INTEGER,
               action TEXT,
               reason TEXT,
               instance TEXT,
               client_address TEXT,
               client_name TEXT,
               reverse_client_name TEXT,
               helo_name TEXT,
               encryption_protocol TEXT,
               encryption_cipher TEXT,
               server_address TEXT,
               server_port TEXT,
               sender TEXT,
               sender_domain TEXT,
               sasl_username TEXT,
               sasl_domain TEXT,
               recipient TEXT,
               recipient_domain TEXT
           )""",
    )

    utils.log_smtp_session(
        engine,
        "REJECT Invalid email address",
        sender_without_ext=ATTACKER_VALUE,
        sender_domain=DOMAIN_VALUE,
        recipient_without_ext="user@example.com",
        recipient_domain="example.com",
    )

    row = utils.execute_sql(
        engine,
        "SELECT sender, sender_domain, recipient FROM smtp_sessions WHERE sender=:sender",
        params={"sender": ATTACKER_VALUE},
    ).fetchone()
    assert row == (ATTACKER_VALUE, DOMAIN_VALUE, "user@example.com")


def test_greylisting_library_binds_settings_and_whitelists(engine):
    utils.execute_sql(
        engine,
        """CREATE TABLE greylisting (
               account TEXT,
               priority INTEGER,
               sender TEXT,
               sender_priority INTEGER,
               active INTEGER
           )""",
    )
    utils.execute_sql(
        engine,
        "CREATE TABLE greylisting_whitelists (account TEXT, sender TEXT, comment TEXT)",
    )

    assert greylisting_library.enable_greylisting(
        engine,
        account="user@example.com",
        sender=ATTACKER_VALUE,
    ) == (True,)
    assert greylisting_library.disable_greylisting(
        engine,
        account="user@example.com",
        sender=ATTACKER_VALUE,
    ) == (True,)
    assert greylisting_library.add_whitelist_sender(
        engine,
        account="user@example.com",
        sender=ATTACKER_VALUE,
        comment=ATTACKER_VALUE,
    ) == (True,)

    setting = utils.execute_sql(
        engine,
        "SELECT sender, active FROM greylisting WHERE account=:account",
        params={"account": "user@example.com"},
    ).fetchone()
    whitelist = utils.execute_sql(
        engine,
        "SELECT sender, comment FROM greylisting_whitelists WHERE account=:account",
        params={"account": "user@example.com"},
    ).fetchone()
    assert setting == (ATTACKER_VALUE, 0)
    assert whitelist == (ATTACKER_VALUE, ATTACKER_VALUE)


def test_greylisting_library_binds_whitelist_domain(engine):
    utils.execute_sql(engine, "CREATE TABLE greylisting_whitelist_domains (domain TEXT)")
    utils.execute_sql(
        engine,
        "CREATE TABLE greylisting_whitelists (account TEXT, sender TEXT, comment TEXT)",
    )
    utils.execute_sql(
        engine,
        "INSERT INTO greylisting_whitelists VALUES ('@.', 'sender', :comment)",
        params={"comment": "AUTO-UPDATE: " + DOMAIN_VALUE},
    )

    assert greylisting_library.add_whitelist_domain(engine, DOMAIN_VALUE) == (True,)
    assert greylisting_library.remove_whitelisted_domain(engine, DOMAIN_VALUE) == (True,)
    assert utils.execute_sql(engine, "SELECT COUNT(*) FROM greylisting_whitelist_domains").fetchone()[0] == 0
    assert utils.execute_sql(engine, "SELECT COUNT(*) FROM greylisting_whitelists").fetchone()[0] == 0


def test_amavisd_external_address_lookup_binds_addresses(engine):
    utils.execute_sql(engine, "CREATE TABLE mailaddr (id INTEGER, email TEXT, priority INTEGER)")
    utils.execute_sql(
        engine,
        "INSERT INTO mailaddr VALUES (1, :email, 100)",
        params={"email": ATTACKER_VALUE},
    )

    assert amavisd_wblist.get_id_of_external_addresses(engine, [ATTACKER_VALUE]) == [1]


def test_wblist_user_creation_binds_account(engine):
    if engine.dialect.name == "postgresql":
        id_definition = "SERIAL PRIMARY KEY"
    elif engine.dialect.name == "mysql":
        id_definition = "INTEGER PRIMARY KEY AUTO_INCREMENT"
    else:
        id_definition = "INTEGER PRIMARY KEY"

    utils.execute_sql(
        engine,
        "CREATE TABLE users (id " + id_definition + ", priority INTEGER, policy_id INTEGER, email TEXT)",
    )

    status, row = wblist.create_user(engine, ATTACKER_VALUE)
    record = wblist.get_user_record(engine, ATTACKER_VALUE)

    assert status is True
    assert row[3] == ATTACKER_VALUE
    assert record[0] is True
    assert record[1]["email"] == ATTACKER_VALUE
