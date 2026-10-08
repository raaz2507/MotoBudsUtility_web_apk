"""Controlled Hi-Res/LDAC opcode test over the verified RFCOMM protocol."""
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


READ_OPCODE = 0x030C
WRITE_OPCODE = 0x030D
NOTIFICATION_OPCODE = 0x0311


def _exchange(sock, opcode, payload=b""):
    packet = _create_legacy_packet(opcode, payload)
    try:
        sock.sendall(packet)
    except OSError as error:
        return {
            "opcode": f"0x{opcode:04X}",
            "payload_hex": payload.hex(" ").upper(),
            "packet_hex": packet.hex(" ").upper(),
            "sent": False,
            "bytes_sent": None,
            "send_error": {
                "type": type(error).__name__,
                "errno": error.errno,
                "winerror": getattr(error, "winerror", None),
                "message": str(error),
            },
            "response": None,
        }
    response = _collect_response(sock)
    expected = f"0x{opcode:04X}"
    response["unsolicited_frames"] = [
        frame for frame in response.get("frames", [])
        if frame.get("opcode") != expected
    ]
    return {
        "opcode": f"0x{opcode:04X}",
        "payload_hex": payload.hex(" ").upper(),
        "packet_hex": packet.hex(" ").upper(),
        "sent": True,
        "bytes_sent": len(packet),
        "response": response,
    }


def _frames(exchange, opcode):
    response = exchange.get("response") or {}
    wanted = f"0x{opcode:04X}"
    return [
        frame for frame in response.get("frames", [])
        if frame.get("opcode") == wanted and frame.get("legacy_parser_accepts")
    ]


def _accepted_response(exchange, opcode):
    response = exchange.get("response") or {}
    frames = response.get("frames", [])
    return bool(
        exchange.get("sent")
        and response.get("status") == "received"
        and frames
        and all(frame.get("legacy_parser_accepts") for frame in frames)
        and _frames(exchange, opcode)
    )


def _state(exchange):
    frames = _frames(exchange, READ_OPCODE)
    return frames[-1]["payload_hex"] if frames else None


def _ack(exchange):
    frames = _frames(exchange, WRITE_OPCODE)
    if not frames:
        return {"received": False, "successful": False, "frames": []}
    successful = any(frame.get("result") == 0 for frame in frames)
    return {"received": True, "successful": successful, "frames": frames}


def _stop_if_no_ack(exchange, label):
    ack = _ack(exchange)
    if not ack["successful"]:
        return f"{label}: no successful 0x030D ACK; stopped without sending another command."
    return None


def run_test():
    result = {
        "device_name": DEVICE_NAME,
        "transport": "Classic Bluetooth RFCOMM",
        "bluetooth_address": BLUETOOTH_ADDRESS,
        "channel": RFCOMM_CHANNEL,
        "connected": False,
        "connection_error": None,
        "handshake": [],
        "before_030C": None,
        "write_on_030D": None,
        "after_on_030C": None,
        "write_off_030D": None,
        "after_off_030C": None,
        "notifications_0311": {"received": False, "frames": []},
        "hires_on_verified": False,
        "hires_off_verified": False,
        "state_030C_meaning": "unconfirmed",
        "notification_0311_meaning": "unconfirmed",
        "stopped_reason": None,
        "socket_closed": False,
    }
    sock = None
    try:
        sock = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
        sock.settimeout(3.0)
        try:
            started = time.perf_counter()
            sock.connect((BLUETOOTH_ADDRESS, RFCOMM_CHANNEL))
            result["connected"] = True
            result["connect_elapsed_ms"] = round((time.perf_counter() - started) * 1000, 3)
        except OSError as error:
            result["connection_error"] = {
                "type": type(error).__name__,
                "errno": error.errno,
                "winerror": getattr(error, "winerror", None),
                "message": str(error),
            }
            result["stopped_reason"] = "RFCOMM connection failed; no packet was sent."
            return result

        for step, (opcode, payload) in enumerate(HANDSHAKE, start=1):
            exchange = _exchange(sock, opcode, payload)
            exchange["step"] = step
            result["handshake"].append(exchange)
            response = exchange.get("response") or {}
            frames = response.get("frames", [])
            if (
                not exchange.get("sent")
                or response.get("status") != "received"
                or not frames
                or not all(frame.get("legacy_parser_accepts") for frame in frames)
            ):
                result["stopped_reason"] = f"Startup handshake failed at step {step}; no Hi-Res command was sent."
                return result
            if step < len(HANDSHAKE):
                time.sleep(INTER_PACKET_DELAY_SECONDS)

        result["before_030C"] = _exchange(sock, READ_OPCODE)
        if not _accepted_response(result["before_030C"], READ_OPCODE):
            result["stopped_reason"] = "Initial 0x030C state read failed or was uninterpretable; no write was sent."
            return result

        result["write_on_030D"] = _exchange(sock, WRITE_OPCODE, b"\x01")
        if not result["write_on_030D"]["sent"]:
            result["stopped_reason"] = "0x030D / 01 failed to send; stopped without retry."
            return result
        stop_reason = _stop_if_no_ack(result["write_on_030D"], "Hi-Res ON")
        if stop_reason:
            result["stopped_reason"] = stop_reason
            return result

        result["after_on_030C"] = _exchange(sock, READ_OPCODE)
        if not _accepted_response(result["after_on_030C"], READ_OPCODE):
            result["stopped_reason"] = "Post-ON 0x030C read failed; OFF command was not sent."
            return result

        result["write_off_030D"] = _exchange(sock, WRITE_OPCODE, b"\x00")
        if not result["write_off_030D"]["sent"]:
            result["stopped_reason"] = "0x030D / 00 failed to send; stopped without retry."
            return result
        stop_reason = _stop_if_no_ack(result["write_off_030D"], "Hi-Res OFF")
        if stop_reason:
            result["stopped_reason"] = stop_reason
            return result

        result["after_off_030C"] = _exchange(sock, READ_OPCODE)
        if not _accepted_response(result["after_off_030C"], READ_OPCODE):
            result["stopped_reason"] = "Final 0x030C read failed or was uninterpretable."
            return result

        before = _state(result["before_030C"])
        after_on = _state(result["after_on_030C"])
        after_off = _state(result["after_off_030C"])
        result["state_030C_payloads"] = {
            "before": before,
            "after_on": after_on,
            "after_off": after_off,
        }
        if before != after_on and after_off == before:
            result["hires_on_verified"] = True
            result["hires_off_verified"] = True
            result["state_030C_meaning"] = "behaviorally correlated with the Hi-Res ON/OFF sequence"

        relevant_exchanges = [
            result["write_on_030D"], result["after_on_030C"],
            result["write_off_030D"], result["after_off_030C"],
        ]
        notifications = [
            frame for exchange in relevant_exchanges
            for frame in _frames(exchange, NOTIFICATION_OPCODE)
        ]
        result["notifications_0311"] = {"received": bool(notifications), "frames": notifications}
        on_notifications = _frames(result["write_on_030D"], NOTIFICATION_OPCODE)
        off_notifications = _frames(result["write_off_030D"], NOTIFICATION_OPCODE)
        if (
            result["hires_on_verified"]
            and result["hires_off_verified"]
            and on_notifications
            and off_notifications
            and on_notifications[-1]["payload_hex"] == after_on
            and off_notifications[-1]["payload_hex"] == after_off
        ):
            result["notification_0311_meaning"] = "payload matched the corresponding 0x030C read-back in both transitions"
        result["stopped_reason"] = "Requested ON/read-back/OFF/read-back sequence completed; no other command sent."
        return result
    except OSError as error:
        result["socket_error"] = {
            "type": type(error).__name__,
            "errno": error.errno,
            "winerror": getattr(error, "winerror", None),
            "message": str(error),
        }
        result["stopped_reason"] = "RFCOMM diagnostic stopped on socket error."
        return result
    finally:
        if sock is not None:
            try:
                sock.close()
                result["socket_closed"] = True
            except OSError as error:
                result["socket_close_error"] = {
                    "type": type(error).__name__,
                    "errno": error.errno,
                    "winerror": getattr(error, "winerror", None),
                    "message": str(error),
                }


if __name__ == "__main__":
    print(json.dumps(run_test(), indent=2))
