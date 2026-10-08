# Battery & Device Status Protocol Specification

## 1. Overview
Motorola Buds report individual battery levels and charging states for the Left Earbud, Right Earbud, and Charging Case over both Classic RFCOMM and BLE GATT.

## 2. Command Flow & Opcodes
* `0x0003`: `DEVICE_NAME` (Query device friendly name string)
* `0x0004`: `HARDWARE_INFO` (Query hardware revision, model number e.g. `XT2443-1`, firmware version e.g. `4110`)
* `0x0005`: `BATTERY_LEVEL` (Query battery status)
* `0x0006`: `PRIMARY_EARBUD` (Query active primary bud: `0x00` = Left, `0x01` = Right)
* `0x0008`: `PRIMARY_EARBUD_CHANGED` (Role switch notification)
* `0x0009`: `BATTERY_LEVEL_CHANGED` (Unsolicited notification upon level change)
* `0x040C`: `IN_CASE_STATUS_IND` (Earbud inserted into or removed from charging case)

## 3. Battery Payload Format (`0x0005` & `0x0009`)
Payload length: 6 bytes `[left_pct, left_charging, right_pct, right_charging, case_pct, case_charging]`

| Offset | Field Name | Data Type | Value Range / Description |
|---|---|---|---|
| `0` | `left_battery` | `uint8` | `0` – `100`% (`0xFF` / `255` = Disconnected / Inactive) |
| `1` | `left_charging` | `uint8` | `0x01` = Charging, `0x00` = Discharging / Not Charging |
| `2` | `right_battery` | `uint8` | `0` – `100`% (`0xFF` / `255` = Disconnected / Inactive) |
| `3` | `right_charging` | `uint8` | `0x01` = Charging, `0x00` = Discharging / Not Charging |
| `4` | `case_battery` | `uint8` | `0` – `100`% (`0xFF` / `255` = Case Lid Closed / Sleep) |
| `5` | `case_charging` | `uint8` | `0x01` = Charging (USB/Qi), `0x00` = Discharging |

## 4. Hardware Info Response (`0x0004`)
The earbud returns a structured TLV or null-delimited ASCII block containing:
* Product Model: `XT2443-1`
* Firmware Build Number: `4110`
* Bluetooth Chipset HW ID
