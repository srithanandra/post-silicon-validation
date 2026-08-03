"""Probe discovery and connection status via pyOCD."""
from __future__ import annotations

from dataclasses import dataclass

from .config import probe_uid, target_override


@dataclass
class DeviceStatus:
    probe_found: bool
    connected: bool
    probe_label: str
    unique_id: str | None = None
    board: str | None = None
    serial: str | None = None
    target_type: str | None = None
    message: str = ""


def get_device_status() -> DeviceStatus:
    try:
        from pyocd.core.helpers import ConnectHelper
    except ImportError as exc:
        return DeviceStatus(
            probe_found=False,
            connected=False,
            probe_label="pyOCD unavailable",
            message=str(exc),
        )

    try:
        probes = ConnectHelper.get_all_connected_probes(blocking=False, unique_id=probe_uid())
    except Exception as exc:  # noqa: BLE001
        return DeviceStatus(
            probe_found=False,
            connected=False,
            probe_label="ST-Link (pyOCD)",
            message=f"probe enumeration failed: {exc}",
        )

    if not probes:
        return DeviceStatus(
            probe_found=False,
            connected=False,
            probe_label="ST-Link (pyOCD)",
            message="no debug probe found",
        )

    chosen = probes[0]

    try:
        session = ConnectHelper.session_with_chosen_probe(
            unique_id=chosen.unique_id,
            target_override=target_override(),
            options={"resume_on_disconnect": True},
            blocking=False,
        )
        if session is None:
            return DeviceStatus(
                probe_found=True,
                connected=False,
                probe_label="ST-Link (pyOCD)",
                unique_id=chosen.unique_id,
                board=getattr(chosen, "description", None) or "STM32 STLink",
                serial=chosen.unique_id,
                message="probe found but session could not be created",
            )
        session.open()
        target = session.target
        part = getattr(target, "part_number", None) or target_override()
        session.close()
        return DeviceStatus(
            probe_found=True,
            connected=True,
            probe_label="ST-Link (pyOCD)",
            unique_id=chosen.unique_id,
            board=getattr(chosen, "description", None) or "STM32 STLink",
            serial=chosen.unique_id,
            target_type=str(part),
            message="SWD connected",
        )
    except Exception as exc:  # noqa: BLE001
        return DeviceStatus(
            probe_found=True,
            connected=False,
            probe_label="ST-Link (pyOCD)",
            unique_id=chosen.unique_id,
            board=getattr(chosen, "description", None) or "STM32 STLink",
            serial=chosen.unique_id,
            message=f"connection failed: {exc}",
        )
