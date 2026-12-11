"""Tests for dynamic environment variable reading in posttroll config."""

import datetime as dt

import pytest
import zmq

from posttroll import config
from posttroll.address_receiver import DEFAULT_ADDRESS_PUBLISH_PORT, get_configured_address_port
from posttroll.backends.zmq import get_tcp_keepalive_options
from posttroll.bbmcast import DEFAULT_BROADCAST_PORT, DEFAULT_MC_GROUP, get_configured_broadcast_port, get_mc_group
from posttroll.message import CURRENT_MESSAGE_VERSION, render_version
from posttroll.ns import DEFAULT_UNSECURE_ZMQ_NAMESERVER_PORT, get_configured_unsecure_zmq_nameserver_port


@pytest.fixture(autouse=True)
def _clean_config():
    """Ensure config has no stale programmatic overrides before and after each test."""
    config.refresh()
    yield
    config.refresh()


def test_config_reads_env_vars_set_changed_and_deleted_after_import(monkeypatch):
    """Test that POSTTROLL_* env vars set, changed, or deleted after import take effect."""
    monkeypatch.delenv("POSTTROLL_BACKEND", raising=False)
    assert config["backend"] == "unsecure_zmq"

    monkeypatch.setenv("POSTTROLL_BACKEND", "secure_zmq")
    assert config["backend"] == "secure_zmq"
    assert "backend" in config
    assert config.to_dict()["backend"] == "secure_zmq"

    monkeypatch.setenv("POSTTROLL_BACKEND", "unsecure_zmq")
    assert config["backend"] == "unsecure_zmq"

    monkeypatch.delenv("POSTTROLL_BACKEND")
    assert config["backend"] == "unsecure_zmq"


def test_port_and_group_env_vars_read_dynamically(monkeypatch):
    """Test that port and multicast group env vars set after import are read when needed."""
    monkeypatch.delenv("NAMESERVER_PORT", raising=False)
    monkeypatch.delenv("POSTTROLL_NAMESERVER_PORT", raising=False)
    monkeypatch.delenv("POSTTROLL_BROADCAST_PORT", raising=False)
    monkeypatch.delenv("POSTTROLL_ADDRESS_PUBLISH_PORT", raising=False)
    monkeypatch.delenv("PYTROLL_MC_GROUP", raising=False)
    monkeypatch.delenv("POSTTROLL_MC_GROUP", raising=False)

    assert get_configured_unsecure_zmq_nameserver_port() == DEFAULT_UNSECURE_ZMQ_NAMESERVER_PORT
    assert get_configured_broadcast_port() == DEFAULT_BROADCAST_PORT
    assert get_configured_address_port() == DEFAULT_ADDRESS_PUBLISH_PORT
    assert get_mc_group() == DEFAULT_MC_GROUP

    monkeypatch.setenv("POSTTROLL_NAMESERVER_PORT", "5599")
    monkeypatch.setenv("POSTTROLL_BROADCAST_PORT", "21299")
    monkeypatch.setenv("POSTTROLL_ADDRESS_PUBLISH_PORT", "16599")
    monkeypatch.setenv("POSTTROLL_MC_GROUP", "226.0.0.42")

    assert get_configured_unsecure_zmq_nameserver_port() == 5599
    assert get_configured_broadcast_port() == 21299
    assert get_configured_address_port() == 16599
    assert get_mc_group() == "226.0.0.42"

    monkeypatch.delenv("POSTTROLL_NAMESERVER_PORT")
    assert get_configured_unsecure_zmq_nameserver_port() == DEFAULT_UNSECURE_ZMQ_NAMESERVER_PORT


def test_config_set_overrides_env_and_restores_on_exit(monkeypatch):
    """Test that config.set overrides environment variables and restores them on exit."""
    monkeypatch.setenv("POSTTROLL_BACKEND", "secure_zmq")
    assert config["backend"] == "secure_zmq"

    with config.set(backend="unsecure_zmq"):
        assert config["backend"] == "unsecure_zmq"

    assert config["backend"] == "secure_zmq"


def test_tcp_keepalive_env_vars_read_dynamically(monkeypatch):
    """Test that TCP keepalive env vars set after import are applied and overridable."""
    for var in (
        "POSTTROLL_TCP_KEEPALIVE",
        "POSTTROLL_TCP_KEEPALIVE_CNT",
        "POSTTROLL_TCP_KEEPALIVE_IDLE",
        "POSTTROLL_TCP_KEEPALIVE_INTVL",
    ):
        monkeypatch.delenv(var, raising=False)

    assert get_tcp_keepalive_options() == {}

    monkeypatch.setenv("POSTTROLL_TCP_KEEPALIVE", "1")
    monkeypatch.setenv("POSTTROLL_TCP_KEEPALIVE_CNT", "10")
    assert get_tcp_keepalive_options() == {
        zmq.TCP_KEEPALIVE: 1,
        zmq.TCP_KEEPALIVE_CNT: 10,
    }

    with config.set(tcp_keepalive=None, tcp_keepalive_cnt=None):
        assert get_tcp_keepalive_options() == {}

    assert get_tcp_keepalive_options() == {
        zmq.TCP_KEEPALIVE: 1,
        zmq.TCP_KEEPALIVE_CNT: 10,
    }


def test_message_version_env_var_read_dynamically(monkeypatch):
    """Test that POSTTROLL_MESSAGE_VERSION set after import is picked up by render_version."""
    monkeypatch.delenv("POSTTROLL_MESSAGE_VERSION", raising=False)
    data = {"time": dt.datetime(2025, 1, 1, tzinfo=dt.timezone.utc)}
    assert render_version(None, data, binary=False) == CURRENT_MESSAGE_VERSION

    monkeypatch.setenv("POSTTROLL_MESSAGE_VERSION", "v1.01")
    assert render_version(None, data, binary=False) == "v1.01"
