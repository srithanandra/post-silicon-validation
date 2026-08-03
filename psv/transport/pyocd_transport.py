"""pyOCD-backed SWD transport for ST-Link V2 + Arm Cortex-M targets.

Wraps pyOCD so the rest of the app never imports it directly. Connection is
retried a bounded number of times (PRD NFR1) and all failures are surfaced as
TransportError rather than leaking pyOCD internals.

All operations here are read-only. Writes are intentionally not implemented in
v1 to avoid any risk of bricking the target via flash/option-byte access
(PRD NFR3); a write path will require explicit opt-in when added.
"""
from __future__ import annotations

import logging
import time

from .base import Transport, TransportError

log = logging.getLogger(__name__)


class PyocdTransport(Transport):
    def __init__(
        self,
        target_override: str = "cortex_m",
        unique_id: str | None = None,
        connect_retries: int = 3,
        retry_delay_s: float = 0.5,
    ) -> None:
        self.target_override = target_override
        self.unique_id = unique_id
        self.connect_retries = max(1, connect_retries)
        self.retry_delay_s = retry_delay_s
        self._session = None
        self._target = None

    def connect(self) -> None:
        # Imported lazily so the model/engine/report layers can be used
        # (and unit-tested with a mock transport) without pyOCD installed.
        from pyocd.core.helpers import ConnectHelper

        last_err: Exception | None = None
        for attempt in range(1, self.connect_retries + 1):
            try:
                session = ConnectHelper.session_with_chosen_probe(
                    unique_id=self.unique_id,
                    target_override=self.target_override,
                    options={"resume_on_disconnect": True},
                    blocking=False,
                )
                if session is None:
                    raise TransportError("no debug probe found")
                session.open()
                self._session = session
                self._target = session.target
                log.info("connected via pyOCD (target_override=%s)", self.target_override)
                return
            except Exception as exc:  # noqa: BLE001 - normalize to TransportError
                last_err = exc
                log.warning("connect attempt %d/%d failed: %s", attempt, self.connect_retries, exc)
                self._safe_close()
                if attempt < self.connect_retries:
                    time.sleep(self.retry_delay_s)

        raise TransportError(
            f"failed to connect after {self.connect_retries} attempt(s): {last_err}"
        ) from last_err

    def disconnect(self) -> None:
        self._safe_close()

    def _safe_close(self) -> None:
        if self._session is not None:
            try:
                self._session.close()
            except Exception as exc:  # noqa: BLE001
                log.debug("error during session close (ignored): %s", exc)
        self._session = None
        self._target = None

    def _require_target(self):
        if self._target is None:
            raise TransportError("not connected; call connect() first")
        return self._target

    def read8(self, address: int) -> int:
        try:
            return self._require_target().read8(address)
        except TransportError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise TransportError(f"read8 @ 0x{address:08X} failed: {exc}") from exc

    def read16(self, address: int) -> int:
        try:
            return self._require_target().read16(address)
        except TransportError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise TransportError(f"read16 @ 0x{address:08X} failed: {exc}") from exc

    def read32(self, address: int) -> int:
        try:
            return self._require_target().read32(address)
        except TransportError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise TransportError(f"read32 @ 0x{address:08X} failed: {exc}") from exc
