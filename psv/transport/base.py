"""Abstract debug transport interface.

The check engine depends only on this interface, never on pyOCD directly
(PRD FR5.1). Swapping in OpenOCD, a mock, or another probe means implementing
this one class.
"""
from __future__ import annotations

from abc import ABC, abstractmethod


class TransportError(Exception):
    """Raised when a transport operation fails (connect, read, write)."""


class Transport(ABC):
    """Read/write access to a target's memory-mapped address space over a debug probe."""

    @abstractmethod
    def connect(self) -> None:
        """Open the probe and establish a debug connection to the target."""

    @abstractmethod
    def disconnect(self) -> None:
        """Close the debug connection and release the probe."""

    @abstractmethod
    def read8(self, address: int) -> int:
        """Read a single byte."""

    @abstractmethod
    def read16(self, address: int) -> int:
        """Read a 16-bit half-word (little-endian)."""

    @abstractmethod
    def read32(self, address: int) -> int:
        """Read a 32-bit word (little-endian)."""

    def read(self, op: str, address: int) -> int:
        """Dispatch a read by width name: 'read8' | 'read16' | 'read32'."""
        try:
            reader = {"read8": self.read8, "read16": self.read16, "read32": self.read32}[op]
        except KeyError:
            raise TransportError(f"unsupported read op: {op!r}")
        return reader(address)

    def __enter__(self) -> "Transport":
        self.connect()
        return self

    def __exit__(self, *exc) -> None:
        self.disconnect()
