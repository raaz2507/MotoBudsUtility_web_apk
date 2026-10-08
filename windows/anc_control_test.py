"""One controlled ANC enable test using the verified legacy RFCOMM protocol."""
import json
import socket
import time

from rfcomm_handshake_test import (
    BLUETOOTH_ADDRESS,
    DEVICE_NAME,
    HANDSHAKE,
    INTER_PACKET_DELAY_SECONDS,
    RFCOMM_CHANNEL,
    _collect_response,
    _create_legacy_packet,
)


ANC_READ_OPCODE = 0x0200
ANC_WRITE_OPCODE = 0x0201
ANC_WRITE_PAYLOAD = b"\x01\x01"


def _send_and_collect(sock, opcode, payload):
    packet = _create_legacy_packet(opcode, payload)
    try:
        sock.sendall(packet)
    except OSError as error:
        return {
            "opcode": f"0x{opcode:04X}",
            "payload_hex": payload.hex(" ").upper(),
            "packet_hex": packet.hex(" ").upper(),
            "transmission_status": "failed_or_partial",
            "bytes_sent": None,
            "send_error": {
                "type": type(error).__name__,
                "errno": error.errno,
                "winerror": getattr(error, "winerror", None),
                "message": str(error),
            },
            "response": None,
        }

    return {
        "opcode": f"0x{opcode:04X}",
        "payload_hex": payload.hex(" ").upper(),
        "packet_hex": packet.hex(" ").upper(),
        "transmission_status": "sent",
        "bytes_sent": len(packet),
        "response": _collect_response(sock),
    }


def _accepted_by_legacy_parser(exchange):
    response = exchange.get("response")
    return bool(
        exchange.get("transmission_status") == "sent"
        and response
        and response["status"] == "received"
        and response["frames"]
        and all(frame["legacy_parser_accepts"] for frame in response["frames"])
    )


def _anc_state(exchange):
    response = exchange.get("response") or {}
    frames = [
        frame for frame in response.get("frames", [])
        if frame["opcode"] == f"0x{ANC_READ_OPCODE:04X}"
        and frame["payload_length"] >= 2
    ]
    if not frames:
        return None
    frame = frames[-1]
    payload = bytes.fromhex(frame["payload_hex"])
    return {
        "ancMode": payload[0],
        "ancSubMode": payload[1],
        "frame": frame,
    }


def run_diagnostic():
    result = {
        "device_name": DEVICE_NAME,
        "transport": "Classic Bluetooth RFCOMM",
        "bluetooth_address": BLUETOOTH_ADDRESS,
        "channel": RFCOMM_CHANNEL,
        "connected": False,
        "connection_error": None,
        "handshake": [],
        "before_read": None,
        "write": None,
        "after_read": None,
        "state_changed": None,
        "consistent_with_ANC_enabled": None,
        "stopped_reason": None,
        "socket_closed": False,
    }
    sock = None
    try:
        sock = socket.socket(
            socket.AF_BLUETOOTH,
            socket.SOCK_STREAM,
            socket.BTPROTO_RFCOMM,
        )
        sock.settimeout(3.0)
        try:
            started = time.perf_counter()
            sock.connect((BLUETOOTH_ADDRESS, RFCOMM_CHANNEL))
            result["connected"] = True
            result["connect_elapsed_ms"] = round(
                (time.perf_counter() - started) * 1000, 3
            )
        except OSError as error:
            result["connection_error"] = {
                "type": type(error).__name__,
                "errno": error.errno,
                "winerror": getattr(error, "winerror", None),
                "message": str(error),
            }
            result["stopped_reason"] = (
                "RFCOMM connection failed; no packets were sent."
            )
            return result

        # The three verified startup packets, each followed by its response.
        for step, (opcode, payload) in enumerate(HANDSHAKE, 1):
            exchange = _send_and_collect(sock, opcode, payload)
            exchange["step"] = step
            result["handshake"].append(exchange)
            if not _accepted_by_legacy_parser(exchange):
                result["stopped_reason"] = (
                    f"Handshake step {step} failed or was not accepted by the "
                    "legacy parser; no ANC command was sent."
                )
                return result
            if step < len(HANDSHAKE):
                time.sleep(INTER_PACKET_DELAY_SECONDS)

        # One baseline ANC-state query.
        result["before_read"] = _send_and_collect(sock, ANC_READ_OPCODE, b"")
        if not _accepted_by_legacy_parser(result["before_read"]):
            result["stopped_reason"] = (
                "Initial ANC read failed or was not accepted by the legacy "
                "parser; no state-changing command was sent."
            )
            return result
        before_state = _anc_state(result["before_read"])
        result["before_read"]["anc_state"] = before_state
        if before_state is None:
            result["stopped_reason"] = (
                "Initial read had no interpretable 0x0200 response; "
                "no state-changing command was sent."
            )
            return result

        # Exactly one legacy ANC write: mode=1, sub_mode=1.
        result["write"] = _send_and_collect(
            sock, ANC_WRITE_OPCODE, ANC_WRITE_PAYLOAD
        )
        if result["write"]["transmission_status"] != "sent":
            result["stopped_reason"] = (
                "ANC write failed or may have been partial; no retry and no "
                "further packet was sent."
            )
            return result

        # One requested read-back; no other command is issued.
        result["after_read"] = _send_and_collect(sock, ANC_READ_OPCODE, b"")
        if not _accepted_by_legacy_parser(result["after_read"]):
            result["stopped_reason"] = (
                "ANC write was transmitted, but the final read was not "
                "accepted by the legacy parser."
            )
            return result
        after_state = _anc_state(result["after_read"])
        result["after_read"]["anc_state"] = after_state
        if after_state is None:
            result["stopped_reason"] = (
                "ANC write was transmitted, but no interpretable final "
                "0x0200 response was received."
            )
            return result

        result["state_changed"] = (
            before_state["ancMode"] != after_state["ancMode"]
            or before_state["ancSubMode"] != after_state["ancSubMode"]
        )
        result["consistent_with_ANC_enabled"] = (
            after_state["ancMode"] == 1 and after_state["ancSubMode"] == 1
        )
        result["stopped_reason"] = (
            "Single ANC write and one read-back completed; no further command sent."
        )
        return result
    except OSError as error:
        result["stopped_reason"] = "RFCOMM diagnostic stopped on socket error."
        result["socket_error"] = {
            "type": type(error).__name__,
            "errno": error.errno,
            "winerror": getattr(error, "winerror", None),
            "message": str(error),
        }
        return result
    finally:
        if sock is not None:
            try:
                sock.close()
                result["socket_closed"] = True
                result["socket_close_result"] = "closed successfully"
            except OSError as error:
                result["socket_close_result"] = {
                    "type": type(error).__name__,
                    "errno": error.errno,
                    "winerror": getattr(error, "winerror", None),
                    "message": str(error),
                }


if __name__ == "__main__":
    print(json.dumps(run_diagnostic(), indent=2))
