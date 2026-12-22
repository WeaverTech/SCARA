"""Testy klienta na atrapie portu: kolejnosc odpowiedzi i linie asynchroniczne."""

import pytest

import scara_client
from scara_client import ScaraClient, ScaraError


class FakeSerial:
    timeout = 0.05

    def __init__(self, *_args, **_kwargs):
        self.rx = ["READY SCARA-FW 2.3"]
        self.script = {}

    def write(self, data):
        self.rx += self.script[data.decode().strip()]

    def readline(self):
        return (self.rx.pop(0) + "\n").encode() if self.rx else b""

    def close(self):
        pass


@pytest.fixture
def robot(monkeypatch):
    monkeypatch.setattr(scara_client.serial, "Serial", FakeSerial)
    return ScaraClient("fake")


def test_limit_hit_does_not_shift_replies(robot):
    robot._serial.script = {"JOG J1 5.000": ["OK"], "PING": [
        "ERR LIMIT_HIT osie: J1 - wymagany ponowny HOME", "OK PONG"]}
    robot.jog("J1", 5, wait=False)
    robot.ping()
    with pytest.raises(ScaraError) as exc:
        robot.wait_done(timeout=0.5)
    assert exc.value.code == "LIMIT_HIT"
    robot.ping()


def test_done_received_during_command(robot):
    robot._serial.script = {"JOG J1 5.000": ["OK"], "PING": ["DONE", "OK PONG"]}
    robot.jog("J1", 5, wait=False)
    robot.ping()
    robot.wait_done(timeout=0.5)


def test_error_reply(robot):
    robot._serial.script = {"JOG J1 5.000": ["ERR NOT_HOMED wykonaj HOME"]}
    with pytest.raises(ScaraError) as exc:
        robot.jog("J1", 5)
    assert exc.value.code == "NOT_HOMED"
