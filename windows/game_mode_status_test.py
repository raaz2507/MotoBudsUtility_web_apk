"""Read Game Mode status over the verified Windows RFCOMM protocol."""
import socket
import time

from rfcomm_handshake_test import (
    BLUETOOTH_ADDRESS,
    HANDSHAKE,
    INTER_PACKET_DELAY_SECONDS,
    RFCOMM_CHANNEL,
    _collect_response,
    _create_legacy_packet,
)


def send_and_receive(sock, opcode, payload):
    packet = _create_legacy_packet(opcode, payload)
    sock.sendall(packet)
    return _collect_response(sock)


def main():
    sock = None
    connected = False
    handshake_ok = False
    try:
        sock = socket.socket(
            socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM
        )
        sock.settimeout(3.0)
        sock.connect((BLUETOOTH_ADDRESS, RFCOMM_CHANNEL))
        connected = True

        for step, (opcode, payload) in enumerate(HANDSHAKE, start=1):
            response = send_and_receive(sock, opcode, payload)
            frames = response["frames"]
            if (
                response["status"] != "received"
                or not frames
                or not all(frame["legacy_parser_accepts"] for frame in frames)
            ):
                print("Connected: true")
                print(f"Handshake: FAILED at step {step} ({response['status']})")
                print(f"Raw handshake response: {response['raw_hex']}")
                return
            if step < len(HANDSHAKE):
                time.sleep(INTER_PACKET_DELAY_SECONDS)
        handshake_ok = True

        # Read-only Game Mode query; intentionally no 0x030F write exists here.
        response = send_and_receive(sock, 0x030E, b"")
        print(f"Connected: {connected}")
        print(f"Handshake: {'OK' if handshake_ok else 'FAILED'}")
        print(f"0x030E response status: {response['status']}")
        print(f"Raw response bytes: {response['raw_hex']}")

        frames = [
            frame for frame in response["frames"]
            if frame["opcode"] == "0x030E"
            and frame["legacy_parser_accepts"]
            and frame["payload_length"] >= 1
        ]
        if not frames:
            print("Game Mode: UNKNOWN (no decodable 0x030E frame)")
            return

        frame = frames[-1]
        value = int(frame["payload_hex"].split()[0], 16)
        if value == 0x01:
            state = "ON"
        elif value == 0x00:
            state = "OFF"
        else:
            state = f"UNKNOWN (0x{value:02X})"
        print(f"0x030E response: {value:02X}")
        print(f"Game Mode: {state}")
        print(f"Raw response frame: {frame['raw_hex']}")
        print(
            "CRC32: received "
            f"{frame['received_crc32']}, calculated {frame['calculated_crc32']} "
            "(informational; legacy parser does not reject on CRC)"
        )
    except OSError as error:
        print(f"Connected: {connected}")
        print(f"Handshake: {'OK' if handshake_ok else 'NOT COMPLETED'}")
        print(
            f"Error: {type(error).__name__}; errno={error.errno}; "
            f"winerror={getattr(error, 'winerror', None)}; {error}"
        )
    finally:
        if sock is not None:
            try:
                sock.close()
                print("Socket closed: true")
            except OSError as error:
                print(f"Socket closed: false ({type(error).__name__}: {error})")


if __name__ == "__main__":
    main()
