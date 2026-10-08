"""Probe Moto Buds Bass BLE GATT services and characteristics for Spatial Audio state."""
import asyncio
import sys
from bleak import BleakClient, BleakScanner

TARGET_MAC = "54:84:50:69:BB:9D"
TARGET_NAME = "moto buds bass"
CUSTOM_SERVICE = "fc9d9fe0-4899-11ee-be56-0242ac120002"
SPATIAL_CHAR_UUIDS = [
    "fc9d9ff0-4899-11ee-be56-0242ac120002",
    "fc9d9ff2-4899-11ee-be56-0242ac120002",
]


async def probe():
    print(f"[*] Scanning for {TARGET_NAME} ({TARGET_MAC})...")
    device = await BleakScanner.find_device_by_address(TARGET_MAC, timeout=10.0)
    if not device:
        print("[-] Device not found via BLE advertisement. Trying direct address connect...")
        device = TARGET_MAC

    print(f"[+] Connecting to {TARGET_MAC} over BLE GATT...")
    async with BleakClient(device, winrt={"use_cached_services": False}, timeout=15.0) as client:
        if not client.is_connected:
            print("[-] BLE connection failed.")
            return

        print(f"[+] Connected to BLE GATT: {client.address}")
        print("\n--- Enumerating Services & Characteristics ---")
        found_target = False
        for service in client.services:
            print(f"\n[Service] {service.uuid} ({service.description})")
            for char in service.characteristics:
                props = ", ".join(char.properties)
                print(f"   [Char] {char.uuid} | Props: [{props}]")
                if char.uuid.lower() in [u.lower() for u in SPATIAL_CHAR_UUIDS]:
                    found_target = True
                    print(f"   >>> TARGET SPATIAL CHAR FOUND: {char.uuid}")
                    if "read" in char.properties:
                        try:
                            val = await client.read_gatt_char(char.uuid)
                            print(f"   >>> READ VALUE: {val.hex(' ').upper()} (len: {len(val)})")
                        except Exception as e:
                            print(f"   >>> READ ERROR: {e}")
                    else:
                        print(f"   >>> Characteristic does NOT support READ (write/notify only).")

        if not found_target:
            print("\n[-] Target spatial characteristics not found in standard enumeration.")

if __name__ == "__main__":
    asyncio.run(probe())
