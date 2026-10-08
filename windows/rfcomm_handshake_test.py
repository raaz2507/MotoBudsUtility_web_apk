"""Send only the three legacy startup handshake packets over RFCOMM."""
import binascii
import json
import socket
import struct
import time


DEVICE_NAME = "moto buds bass"
BLUETOOTH_ADDRESS = "54:84:50:69:BB:9D"
RFCOMM_CHANNEL = 16
CONNECT_TIMEOUT_SECONDS = 3.0
FIRST_RESPONSE_TIMEOUT_SECONDS = 0.5
RESPONSE_IDLE_TIMEOUT_SECONDS = 0.2
RESPONSE_COLLECTION_LIMIT_SECONDS = 1.5
INTER_PACKET_DELAY_SECONDS = 0.2
HEAD = b"HEAD"
TAIL = b"TAIL"
HANDSHAKE = (
    (0x0000, b""),
    (0x000B, b"\xfc\xff\x05\x00"),
    (0x0010, b""),
)


def _error_details(error):
    return {
        "type": type(error).__name__,
        "code": getattr(error, "errno", None),
        "winerror": getattr(error, "winerror", None),
        "message": str(error),
    }


def _create_legacy_packet(opcode, payload):
    """Byte-for-byte copy of MotoBudsController._create_packet()."""
    packet = bytearray()
    packet.extend(HEAD)

    total_len = 8 + len(payload)
    packet.extend(total_len.to_bytes(2, byteorder="little"))

    packet.extend(opcode.to_bytes(2, byteorder="big"))
    packet.append(128)
    packet.append(0)
    packet.extend(len(payload).to_bytes(2, byteorder="little"))
    packet.extend(int(0).to_bytes(2, byteorder="little"))

    packet.extend(payload)

    crc = binascii.crc32(packet) & 0xFFFFFFFF
    packet.extend(struct.pack("<I", crc))

    packet.extend(TAIL)
    return bytes(packet)


def _frame_details(frame_bytes):
    declared_length = int.from_bytes(frame_bytes[4:6], "little")
    opcode = int.from_bytes(frame_bytes[6:8], "big")
    frame_type = frame_bytes[8]
    result = frame_bytes[9]
    payload_length = int.from_bytes(frame_bytes[10:12], "little")
    sequence = int.from_bytes(frame_bytes[12:14], "little")
    payload_end = 14 + payload_length
    payload = frame_bytes[14:payload_end]
    crc_offset = payload_end
    received_crc = struct.unpack("<I", frame_bytes[crc_offset:crc_offset + 4])[0]
    calculated_crc = binascii.crc32(frame_bytes[:crc_offset]) & 0xFFFFFFFF
    head_valid = frame_bytes[:4] == HEAD
    tail_valid = frame_bytes[crc_offset + 4:crc_offset + 8] == TAIL
    length_consistent = declared_length == 8 + payload_length
    crc_valid = received_crc == calculated_crc
    legacy_parser_accepts = head_valid and len(frame_bytes) >= 22 + payload_length

    return {
        "status": "complete_frame",
        "head_valid": head_valid,
        "tail_valid": tail_valid,
        "declared_length": declared_length,
        "opcode": f"0x{opcode:04X}",
        "type": f"0x{frame_type:02X}",
        "result": result,
        "payload_length": payload_length,
        "length_consistent": length_consistent,
        "sequence": sequence,
        "payload_hex": payload.hex(" ").upper(),
        "received_crc32": f"{received_crc:08X}",
        "calculated_crc32": f"{calculated_crc:08X}",
        "crc_valid": crc_valid,
        "legacy_parser_crc_checked": False,
        "legacy_parser_accepts": legacy_parser_accepts,
        "raw_hex": frame_bytes.hex(" ").upper(),
    }


def _consume_complete_frames(buffer, frames, unframed_prefixes, malformed_data):
    while buffer:
        head_index = buffer.find(HEAD)
        if head_index < 0:
            return
        if head_index:
            unframed_prefixes.append(bytes(buffer[:head_index]))
            del buffer[:head_index]
        if len(buffer) < 6:
            return

        if len(buffer) < 14:
            return
        payload_length = int.from_bytes(buffer[10:12], "little")
        frame_size = 22 + payload_length
        if len(buffer) < frame_size:
            return

        frame_bytes = bytes(buffer[:frame_size])
        frames.append(_frame_details(frame_bytes))
        del buffer[:frame_size]


def _collect_response(bluetooth_socket):
    raw = bytearray()
    accumulator = bytearray()
    frames = []
    unframed_prefixes = []
    malformed_data = []
    started_at = time.perf_counter()
    deadline = started_at + RESPONSE_COLLECTION_LIMIT_SECONDS
    first_receive = True
    collection_ended_by = None
    receive_error = None

    while True:
        remaining = deadline - time.perf_counter()
        if remaining <= 0:
            collection_ended_by = "collection_limit"
            break
        timeout = FIRST_RESPONSE_TIMEOUT_SECONDS if first_receive else RESPONSE_IDLE_TIMEOUT_SECONDS
        bluetooth_socket.settimeout(min(timeout, remaining))
        try:
            chunk = bluetooth_socket.recv(4096)
        except socket.timeout:
            collection_ended_by = "timeout" if first_receive else "idle_timeout"
            break
        except OSError as error:
            receive_error = _error_details(error)
            collection_ended_by = "socket_error"
            break

        if not chunk:
            collection_ended_by = "peer_closed"
            break

        first_receive = False
        raw.extend(chunk)
        accumulator.extend(chunk)
        _consume_complete_frames(accumulator, frames, unframed_prefixes, malformed_data)

    trailing = bytes(accumulator)
    if receive_error:
        status = "socket_error"
    elif collection_ended_by == "peer_closed" and raw:
        status = "peer_closed"
    elif not raw and collection_ended_by == "timeout":
        status = "timeout"
    elif trailing or unframed_prefixes or malformed_data:
        status = "incomplete_frame"
    elif raw:
        status = "received"
    else:
        status = "no_data"

    elapsed_ms = round((time.perf_counter() - started_at) * 1000, 3)
    return {
        "status": status,
        "bytes_received": len(raw),
        "raw_hex": raw.hex(" ").upper(),
        "frames": frames,
        "incomplete_trailing_hex": trailing.hex(" ").upper(),
        "unframed_prefix_hex": [item.hex(" ").upper() for item in unframed_prefixes],
        "malformed_data_hex": [item.hex(" ").upper() for item in malformed_data],
        "collection_ended_by": collection_ended_by,
        "receive_elapsed_ms": elapsed_ms,
        "error": receive_error,
    }


def run_handshake_diagnostic():
    result = {
        "device_name": DEVICE_NAME,
        "transport": "Classic Bluetooth RFCOMM",
        "bluetooth_address": BLUETOOTH_ADDRESS,
        "channel": RFCOMM_CHANNEL,
        "socket_creation": {"success": False},
        "connected": False,
        "connection_elapsed_ms": None,
        "connection_error": None,
        "handshake": [],
        "handshake_elapsed_ms": None,
        "stopped_reason": None,
        "socket_close_result": "not_applicable",
        "socket_closed": False,
    }
    bluetooth_socket = None
    handshake_started = None

    try:
        try:
            bluetooth_socket = socket.socket(
                socket.AF_BLUETOOTH,
                socket.SOCK_STREAM,
                socket.BTPROTO_RFCOMM,
            )
            result["socket_creation"] = {"success": True}
        except OSError as error:
            result["socket_creation"] = {"success": False, "error": _error_details(error)}
            result["stopped_reason"] = "RFCOMM socket creation failed; no packet was sent."
            return result

        try:
            bluetooth_socket.settimeout(CONNECT_TIMEOUT_SECONDS)
        except OSError as error:
            result["connection_error"] = _error_details(error)
            result["stopped_reason"] = "Could not set RFCOMM connection timeout; no packet was sent."
            return result
        connect_started = time.perf_counter()
        try:
            # Same direct RFCOMM address representation as the legacy controller.
            bluetooth_socket.connect((BLUETOOTH_ADDRESS, RFCOMM_CHANNEL))
            result["connected"] = True
        except OSError as error:
            result["connection_error"] = _error_details(error)
            result["stopped_reason"] = "RFCOMM connection failed; no packet was sent."
            return result
        finally:
            result["connection_elapsed_ms"] = round(
                (time.perf_counter() - connect_started) * 1000, 3
            )

        handshake_started = time.perf_counter()
        for step, (opcode, payload) in enumerate(HANDSHAKE, start=1):
            packet = _create_legacy_packet(opcode, payload)
            item = {
                "step": step,
                "opcode": f"0x{opcode:04X}",
                "payload_hex": payload.hex(" ").upper(),
                "packet_hex": packet.hex(" ").upper(),
                "transmission_status": "not_attempted",
                "bytes_sent": None,
                "send_error": None,
                "response": None,
                "send_elapsed_ms": None,
            }
            result["handshake"].append(item)

            send_started = time.perf_counter()
            try:
                bluetooth_socket.sendall(packet)
                item["transmission_status"] = "sent"
                item["bytes_sent"] = len(packet)
            except OSError as error:
                item["transmission_status"] = "failed; partial byte count is unknown"
                item["send_error"] = _error_details(error)
                item["send_elapsed_ms"] = round(
                    (time.perf_counter() - send_started) * 1000, 3
                )
                result["stopped_reason"] = "Packet transmission failed or was partial; stopped without retrying."
                break
            item["send_elapsed_ms"] = round(
                (time.perf_counter() - send_started) * 1000, 3
            )

            item["response"] = _collect_response(bluetooth_socket)
            response = item["response"]
            if response["status"] == "timeout":
                result["stopped_reason"] = f"Handshake step {step} response timed out; stopped before sending the next packet."
                break
            if response["status"] != "received":
                result["stopped_reason"] = f"Handshake step {step} response was uncertain ({response['status']}); stopped before sending the next packet."
                break
            if not response["frames"] or not all(frame["legacy_parser_accepts"] for frame in response["frames"]):
                result["stopped_reason"] = f"Handshake step {step} response was not accepted by the legacy parser; stopped before sending the next packet."
                break

            if step < len(HANDSHAKE):
                time.sleep(INTER_PACKET_DELAY_SECONDS)

        result["handshake_elapsed_ms"] = round(
            (time.perf_counter() - handshake_started) * 1000, 3
        )
        if result["stopped_reason"] is None:
            result["stopped_reason"] = "All three known legacy startup handshake packets completed."
        return result
    finally:
        if bluetooth_socket is not None:
            try:
                bluetooth_socket.close()
                result["socket_close_result"] = "closed successfully"
                result["socket_closed"] = True
            except OSError as error:
                result["socket_close_result"] = {"error": _error_details(error)}


if __name__ == "__main__":
    print(json.dumps(run_handshake_diagnostic(), indent=2))
