"""Regression tests for SPF IP/network membership without live DNS."""
import pytest

from libs import dnsspf


@pytest.mark.parametrize(
    "ip, allowed_ips, expected",
    [
        ("192.0.2.220", {"192.0.2.192/26"}, True),
        ("192.0.2.191", {"192.0.2.192/26"}, False),
        ("192.0.2.255", {"192.0.2.192/26"}, True),
        ("192.0.2.65", {"192.0.2.64/26"}, True),
        ("192.0.2.129", {"192.0.2.128/26"}, True),
        ("192.0.2.200", {"192.0.2.0/24"}, True),
        ("192.0.3.1", {"192.0.2.0/24"}, False),
        ("129.0.0.1", {"128.0.0.0/7"}, True),
        ("127.255.255.254", {"128.0.0.0/7"}, False),
        ("192.0.2.220", {"192.0.2.220"}, True),
        ("192.0.2.221", {"192.0.2.220"}, False),
        ("2001:db8:1::1", {"2001:db8::/32"}, True),
        ("2001:db9::1", {"2001:db8::/32"}, False),
        ("2001:db8::2", {"2001:db8::2"}, True),
        ("2001:db8::3", {"2001:db8::2"}, False),
        ("192.0.2.220", {"2001:db8::/32"}, False),
    ],
)
def test_is_allowed_server_in_spf_cidr(monkeypatch, ip, allowed_ips, expected):
    monkeypatch.setattr(
        dnsspf, "query_spf",
        lambda **kwargs: {"spf": "v=spf1 -all", "queried_domains": set()},
    )
    monkeypatch.setattr(
        dnsspf, "parse_spf", lambda **kwargs: {"ips": allowed_ips},
    )
    assert dnsspf.is_allowed_server_in_spf("example.test", ip) is expected
