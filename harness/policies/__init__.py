"""Serial commit-policy packs.

Each subpackage describes one enqueue-accounting authority used by the
serial differential gate. The machine-readable truth is the
``expected_trace.json`` produced by ``harness/serial_model.py gen``; the
``__init__`` metadata here is the platform-facing description of the pack.
"""

from . import serial_start_commit, serial_stop_commit

POLICIES = {
    serial_start_commit.POLICY_NAME: serial_start_commit,
    serial_stop_commit.POLICY_NAME: serial_stop_commit,
}

__all__ = ["POLICIES", "serial_start_commit", "serial_stop_commit"]
