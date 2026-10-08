"""One controlled Off/Normal test using the verified legacy RFCOMM protocol."""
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


def exchange(sock, opcode, payload):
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
                "type": type(error).__name__, "errno": error.errno,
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


def accepted(exchange_result):
    response = exchange_result.get("response")
    return bool(
        exchange_result.get("transmission_status") == "sent"
        and response and response["status"] == "received"
        and response["frames"]
        and all(frame["legacy_parser_accepts"] for frame in response["frames"])
    )


def anc_state(exchange_result):
    response = exchange_result.get("response") or {}
    for frame in response.get("frames", []):
        if frame["opcode"] == "0x0200" and frame["payload_length"] >= 2:
            payload = bytes.fromhex(frame["payload_hex"])
            return {
                "ancMode": payload[0], "ancSubMode": payload[1], "frame": frame,
            }
    return None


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
        "notification_0204_frames": [],
        "notification_0204_payloads": [],
        "consistent_with_off_normal": None,
        "stopped_reason": None,
        "socket_closed": False,
    }
    sock = None
    try:
        sock = socket.socket(
            socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM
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
                "type": type(error).__name__, "errno": error.errno,
                "winerror": getattr(error, "winerror", None),
                "message": str(error),
            }
            result["stopped_reason"] = (
                "RFCOMM connection failed; no packets were sent."
            )
            return result

        for step, (opcode, payload) in enumerate(HANDSHAKE, 1):
            item = exchange(sock, opcode, payload)
            item["step"] = step
            result["handshake"].append(item)
            if not accepted(item):
                result["stopped_reason"] = (
                    f"Handshake step {step} failed or was not accepted by the "
                    "legacy parser; ANC read/write was not sent."
                )
                return result
            if step < len(HANDSHAKE):
                time.sleep(INTER_PACKET_DELAY_SECONDS)

        result["before_read"] = exchange(sock, 0x0200, b"")
        if not accepted(result["before_read"]):
            result["stopped_reason"] = (
                "Initial ANC read failed; Off/Normal command was not sent."
            )
            return result
        before = anc_state(result["before_read"])
        result["before_read"]["anc_state"] = before
        if before is None:
            result["stopped_reason"] = (
                "Initial 0x0200 response had no interpretable state; "
                "Off/Normal command was not sent."
            )
            return result

        # Legacy source explicitly maps Off/Normal to opcode 0x0201/payload 00 00.
        result["write"] = exchange(sock, 0x0201, b"\x00\x00")
        if result["write"]["transmission_status"] != "sent":
            result["stopped_reason"] = (
                "Off/Normal write failed or may have been partial; "
                "no retry/read-back was sent."
            )
            return result

        write_frames = (result["write"].get("response") or {}).get("frames", [])
        notifications = [
            frame for frame in write_frames if frame["opcode"] == "0x0204"
        ]
        result["notification_0204_frames"] = notifications
        result["notification_0204_payloads"] = [
            frame["payload_hex"] for frame in notifications
        ]

        # Exactly one requested read-back; no further state-changing command follows.
        result["after_read"] = exchange(sock, 0x0200, b"")
        if not accepted(result["after_read"]):
            result["stopped_reason"] = (
                "Off/Normal write was sent, but the final ANC read was not "
                "accepted by the legacy parser."
            )
            return result
        after = anc_state(result["after_read"])
        result["after_read"]["anc_state"] = after
        if after is None:
            result["stopped_reason"] = (
                "Off/Normal write was sent, but no interpretable final "
                "0x0200 state was received."
            )
            return result

        result["state_changed"] = (
            (before["ancMode"], before["ancSubMode"])
            != (after["ancMode"], after["ancSubMode"])
        )
        result["consistent_with_off_normal"] = (
            after["ancMode"] == 0 and after["ancSubMode"] == 0
        )
        result["stopped_reason"] = (
            "Single Off/Normal write and one read-back completed; "
            "no further command sent."
        )
        return result
    except OSError as error:
        result["stopped_reason"] = "RFCOMM diagnostic stopped on socket error."
        result["socket_error"] = {
            "type": type(error).__name__, "errno": error.errno,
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
                    "type": type(error).__name__, "errno": error.errno,
                    "winerror": getattr(error, "winerror", None),
                    "message": str(error),
                }


if __name__ == "__main__":
    print(json.dumps(run_diagnostic(), indent=2))
