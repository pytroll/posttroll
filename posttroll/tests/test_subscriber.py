"""Tests for receive timeouts in the ZeroMQ subscriber."""

from contextlib import closing

import pytest

from posttroll.backends.zmq import subscriber


@pytest.mark.parametrize(("timeout", "expected_waits"), [(4, [4, 2]), (0, [0])])
def test_hooks_do_not_extend_receive_timeout(monkeypatch, timeout, expected_waits):
    """A steady stream of publisher announcements cannot postpone the timeout."""
    now = 0
    waits = []
    announcements = []

    def receive(hook, *, timeout):
        nonlocal now
        waits.append(timeout)
        if len(waits) > 2 * len(expected_waits):
            pytest.fail("Polled again after the deadline")
        now += 2
        yield "announcement", hook

    monkeypatch.setattr(subscriber, "perf_counter", lambda: now)
    with closing(subscriber.ZMQSubscriber()) as sub:
        sub.add_hook_pull("inproc://announcements", announcements.append)
        monkeypatch.setattr(sub._sock_receiver, "receive", receive)
        with closing(sub.recv(timeout)) as messages:
            assert next(messages) is None
            assert waits == expected_waits
            now += 100
            assert next(messages) is None

    assert waits == expected_waits * 2
    assert announcements == ["announcement"] * len(waits)


@pytest.mark.parametrize(("timeout", "second_wait"), [(4, 3), (None, None), (-1, -1)])
def test_only_delivered_messages_restart_timeout(monkeypatch, timeout, second_wait):
    """Filtered messages use up time but time spent by the caller does not."""
    now = 0
    waits = []
    data = iter(["filtered", "first", "second"])

    def receive(socket, *, timeout):
        nonlocal now
        waits.append(timeout)
        now += 1
        yield next(data), socket

    monkeypatch.setattr(subscriber, "perf_counter", lambda: now)
    with closing(subscriber.ZMQSubscriber("inproc://events", message_filter=lambda msg: msg != "filtered")) as sub:
        monkeypatch.setattr(sub._sock_receiver, "receive", receive)
        with closing(sub.recv(timeout)) as messages:
            assert next(messages) == "first"
            now += 100
            assert next(messages) == "second"

    assert waits == [timeout, second_wait, timeout]


def test_hook_after_message_uses_next_timeout(monkeypatch):
    """Count a hook from the same poll when waiting for the next message."""
    now = 0
    waits = []

    def on_announcement(message):
        nonlocal now
        now += 1

    def receive(socket, hook, *, timeout):
        waits.append(timeout)
        if len(waits) == 1:
            yield "first", socket
            yield "announcement", hook
        else:
            raise TimeoutError

    monkeypatch.setattr(subscriber, "perf_counter", lambda: now)
    with closing(subscriber.ZMQSubscriber("inproc://events")) as sub:
        sub.add_hook_pull("inproc://announcements", on_announcement)
        monkeypatch.setattr(sub._sock_receiver, "receive", receive)
        with closing(sub.recv(4)) as messages:
            assert next(messages) == "first"
            now += 100
            assert next(messages) is None
            assert next(messages) is None

    assert waits == [4, 3, 4]
