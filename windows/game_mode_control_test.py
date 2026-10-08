"""One controlled Game Mode ON test over the verified legacy RFCOMM path."""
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
            "sent": False,
            "error": _error(error),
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


def _error(error):
    return {
        "type": type(error).__name__,
        "errno": error.errno,
        "winerror": getattr(error, "winerror", None),
        "message": str(error),
    }


def _accepted(result):
    response = result.get("response")
    return bool(
        result.get("sent") and response
        and response["status"] == "received"
        and response["frames"]
        and all(frame["legacy_parser_accepts"] for frame in response["frames"])
    )


def _compact_response(response):
    if response is None:
        return None
    return {
        "status": response["status"],
        "bytes_received": response["bytes_received"],
        "raw_hex": response["raw_hex"],
        "frames": [
            {
                "opcode": frame["opcode"],
                "type": frame["type"],
                "result": frame["result"],
                "payload_length": frame["payload_length"],
                "sequence": frame["sequence"],
                "payload_hex": frame["payload_hex"],
                "received_crc32": frame["received_crc32"],
                "calculated_crc32": frame["calculated_crc32"],
                "legacy_parser_accepts": frame["legacy_parser_accepts"],
                "raw_hex": frame["raw_hex"],
            }
            for frame in response["frames"]
        ],
        "incomplete_trailing_hex": response["incomplete_trailing_hex"],
        "error": response["error"],
    }


def _game_state(exchange_result):
    response = exchange_result.get("response") or {}
    frames = [frame for frame in response.get("frames", [])
              if frame["opcode"] == "0x030E" and frame["payload_length"] >= 1]
    if not frames:
        return None
    frame = frames[-1]
    first_byte = int(frame["payload_hex"].split()[0], 16)
    return {
        "first_payload_byte": f"0x{first_byte:02X}",
        "game_mode_on": first_byte in (0x01, 0x19),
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
        "conclusion": "NOT VERIFIED",
        "stopped_reason": None,
        "socket_closed": False,
    }
    sock = None
    try:
        sock = socket.socket(
            socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM
        )
        sock.settimeout(3.0)
        started = time.perf_counter()
        try:
            sock.connect((BLUETOOTH_ADDRESS, RFCOMM_CHANNEL))
            result["connected"] = True
            result["connect_elapsed_ms"] = round(
                (time.perf_counter() - started) * 1000, 3
            )
        except OSError as error:
            result["connection_error"] = _error(error)
            result["stopped_reason"] = (
                "RFCOMM connection failed; no packets were sent."
            )
            return result

        for step, (opcode, payload) in enumerate(HANDSHAKE, 1):
            item = exchange(sock, opcode, payload)
            item["step"] = step
            item["response"] = _compact_response(item.get("response"))
            result["handshake"].append(item)
            if not item["sent"] or item["response"]["status"] != "received" or not item["response"]["frames"] or not all(frame["legacy_parser_accepts"] for frame in item["response"]["frames"]):
                result["stopped_reason"] = (
                    f"Handshake step {step} failed or was not accepted; "
                    "Game Mode read/write was not sent."
                )
                return result
            if step < len(HANDSHAKE):
                time.sleep(INTER_PACKET_DELAY_SECONDS)

        result["before_read"] = exchange(sock, 0x030E, b"")
        if not _accepted(result["before_read"]):
            result["before_read"]["response"] = _compact_response(
                result["before_read"].get("response")
            )
            result["stopped_reason"] = (
                "Game Mode baseline read failed; no write was sent."
            )
            return result
        result["before_read"]["response"] = _compact_response(
            result["before_read"]["response"]
        )
        result["before_read"]["game_state"] = _game_state(result["before_read"])
        if result["before_read"]["game_state"] is None:
            result["stopped_reason"] = (
                "No decodable 0x030E baseline frame; no write was sent."
            )
            return result

        result["write"] = exchange(sock, 0x030F, b"\x01")
        if not result["write"]["sent"]:
            result["stopped_reason"] = "Game Mode write failed/partial; no retry or further packet sent."
            return result
        result["write"]["response"] = _compact_response(
            result["write"]["response"]
        )
        write_frames = result["write"]["response"]["frames"]
        result["write"]["ack_frames"] = [
            frame for frame in write_frames if frame["opcode"] == "0x030F"
        ]
        result["write"]["notification_frames"] = [
            frame for frame in write_frames if frame["opcode"] == "0x0312"
        ]

        result["after_read"] = exchange(sock, 0x030E, b"")
        if _accepted(result["after_read"]):
            result["after_read"]["response"] = _compact_response(
                result["after_read"]["response"]
            )
            result["after_read"]["game_state"] = _game_state(
                result["after_read"]
            )
        else:
            result["after_read"]["response"] = _compact_response(
                result["after_read"].get("response")
            )
        state = result["after_read"].get("game_state")
        result["conclusion"] = (
            "Game Mode ON verified"
            if state and state["game_mode_on"]
            else "NOT VERIFIED"
        )
        result["stopped_reason"] = (
            "One Game Mode ON write and one read-back completed; stopped."
        )
        return result
    except OSError as error:
        result["socket_error"] = _error(error)
        result["stopped_reason"] = "RFCOMM diagnostic stopped on socket error."
        return result
    finally:
        if sock is not None:
            try:
                sock.close()
                result["socket_closed"] = True
                result["socket_close_result"] = "closed successfully"
            except OSError as error:
                result["socket_close_result"] = _error(error)


if __name__ == "__main__":
    print(json.dumps(run_diagnostic(), indent=2))
