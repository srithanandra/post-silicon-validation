"""In-memory transport for tests and offline development.

Backed by a dict of {address: value}. Reads of unset addresses raise
TransportError, which the engine maps to INDETERMINATE.
"""
from __future__ import annotations

from .base import Transport, TransportError


class MockTransport(Transport):
    def __init__(self, memory: dict[int, int] | None = None) -> None:
        # Values are stored per-width-agnostic word; reads mask to the width.
        self.memory: dict[int, int] = dict(memory or {})
        self.connected = False

    def connect(self) -> None:
        self.connected = True

    def disconnect(self) -> None:
        self.connected = False

    def _get(self, address: int, mask: int) -> int:
        if not self.connected:
            raise TransportError("not connected")
        if address not in self.memory:
            raise TransportError(f"no mock value at 0x{address:08X}")
        return self.memory[address] & mask

    def read8(self, address: int) -> int:
        return self._get(address, 0xFF)

    def read16(self, address: int) -> int:
        return self._get(address, 0xFFFF)

    def read32(self, address: int) -> int:
        return self._get(address, 0xFFFFFFFF)
