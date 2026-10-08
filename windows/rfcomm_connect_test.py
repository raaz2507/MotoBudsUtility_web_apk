"""One-shot, connect-only RFCOMM diagnostic. Sends and receives no data."""
import json
import socket
import time


DEVICE_NAME = "moto buds bass"
BLUETOOTH_ADDRESS = "54:84:50:69:BB:9D"
RFCOMM_CHANNEL = 16
CONNECT_TIMEOUT_SECONDS = 3.0


def _error_details(error):
    return {
        "type": type(error).__name__,
        "code": getattr(error, "errno", None),
        "winerror": getattr(error, "winerror", None),
        "message": str(error),
    }


def run_connect_only_diagnostic():
    result = {
        "device_name": DEVICE_NAME,
        "transport": "Classic Bluetooth RFCOMM",
        "bluetooth_address": BLUETOOTH_ADDRESS,
        "channel": RFCOMM_CHANNEL,
        "socket_creation": {"success": False},
        "connected": False,
        "connect_elapsed_ms": None,
        "connect_error": None,
        "bytes_sent": 0,
        "bytes_received": 0,
        "socket_close_result": "not_applicable",
        "socket_closed": False,
    }
    bluetooth_socket = None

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
            return result

        try:
            bluetooth_socket.settimeout(CONNECT_TIMEOUT_SECONDS)
            started_at = time.perf_counter()
            try:
                # Matches the legacy controller's (MAC, numeric channel) address tuple.
                bluetooth_socket.connect((BLUETOOTH_ADDRESS, RFCOMM_CHANNEL))
                result["connected"] = True
            except OSError as error:
                result["connect_error"] = _error_details(error)
            finally:
                result["connect_elapsed_ms"] = round(
                    (time.perf_counter() - started_at) * 1000, 3
                )
        finally:
            try:
                bluetooth_socket.close()
                result["socket_close_result"] = "closed successfully"
                result["socket_closed"] = True
            except OSError as error:
                result["socket_close_result"] = {
                    "error": _error_details(error),
                }
    finally:
        if bluetooth_socket is not None and not result["socket_closed"]:
            try:
                bluetooth_socket.close()
                result["socket_closed"] = True
                if isinstance(result["socket_close_result"], str):
                    result["socket_close_result"] = "closed successfully on cleanup retry"
            except OSError:
                pass

    return result


if __name__ == "__main__":
    print(json.dumps(run_connect_only_diagnostic(), indent=2))
