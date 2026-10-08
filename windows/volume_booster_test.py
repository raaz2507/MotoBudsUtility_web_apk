"""Controlled Volume Booster opcode discovery over verified RFCOMM."""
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


READ_OPCODE = 0x0313
WRITE_OPCODE = 0x0314
NOTIFICATION_OPCODE = 0x0315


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
    return {
        "opcode": f"0x{opcode:04X}",
        "payload_hex": payload.hex(" ").upper(),
        "packet_hex": packet.hex(" ").upper(),
        "sent": True,
        "bytes_sent": len(packet),
        "response": _collect_response(sock),
    }


def _parser_accepted(exchange):
    response = exchange.get("response")
    return bool(
        exchange.get("sent")
        and response
        and response.get("status") == "received"
        and response.get("frames")
        and all(frame.get("legacy_parser_accepts") for frame in response["frames"])
    )


def _frames(exchange, opcode):
    response = exchange.get("response") or {}
    expected = f"0x{opcode:04X}"
    return [
        frame for frame in response.get("frames", [])
        if frame.get("opcode") == expected and frame.get("legacy_parser_accepts")
    ]


def _candidate_values(exchange):
    return [frame["payload_hex"] for frame in _frames(exchange, READ_OPCODE)]


def run_test():
    result = {
        "device_name": DEVICE_NAME,
        "transport": "Classic Bluetooth RFCOMM",
        "bluetooth_address": BLUETOOTH_ADDRESS,
        "channel": RFCOMM_CHANNEL,
        "connected": False,
        "connection_error": None,
        "handshake": [],
        "before_0313": None,
        "write_on_0314": None,
        "after_on_0313": None,
        "write_off_0314": None,
        "after_off_0313": None,
        "notification_0315": {"received": False, "frames": []},
        "volume_booster_on_verified": False,
        "volume_booster_off_verified": False,
        "opcode_0313_meaning": "unconfirmed",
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
            if not _parser_accepted(exchange):
                result["stopped_reason"] = f"Handshake failed at step {step}; Volume Booster test stopped."
                return result
            if step < len(HANDSHAKE):
                time.sleep(INTER_PACKET_DELAY_SECONDS)

        result["before_0313"] = _exchange(sock, READ_OPCODE)
        if not result["before_0313"]["sent"]:
            result["stopped_reason"] = "Initial 0x0313 request failed to send; no state-changing command was sent."
            return result

        result["write_on_0314"] = _exchange(sock, WRITE_OPCODE, b"\x01")
        if not result["write_on_0314"]["sent"]:
            result["stopped_reason"] = "0x0314 / 01 failed to send; stopped without retry."
            return result

        result["after_on_0313"] = _exchange(sock, READ_OPCODE)
        if not result["after_on_0313"]["sent"]:
            result["stopped_reason"] = "Post-ON 0x0313 request failed to send; OFF command was not sent."
            return result

        result["write_off_0314"] = _exchange(sock, WRITE_OPCODE, b"\x00")
        if not result["write_off_0314"]["sent"]:
            result["stopped_reason"] = "0x0314 / 00 failed to send; stopped without retry."
            return result

        result["after_off_0313"] = _exchange(sock, READ_OPCODE)
        if not result["after_off_0313"]["sent"]:
            result["stopped_reason"] = "Final 0x0313 request failed to send."
            return result

        write_exchanges = [result["write_on_0314"], result["write_off_0314"]]
        notifications = [
            frame for exchange in write_exchanges
            for frame in _frames(exchange, NOTIFICATION_OPCODE)
        ]
        result["notification_0315"] = {"received": bool(notifications), "frames": notifications}

        before = _candidate_values(result["before_0313"])
        after_on = _candidate_values(result["after_on_0313"])
        after_off = _candidate_values(result["after_off_0313"])
        result["candidate_0313_payloads"] = {
            "before": before,
            "after_on": after_on,
            "after_off": after_off,
        }
        if before and after_on and after_off and before == after_off and before != after_on:
            result["volume_booster_on_verified"] = True
            result["volume_booster_off_verified"] = True
            result["opcode_0313_meaning"] = "behaviorally correlated with Volume Booster in this ON/OFF sequence"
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
