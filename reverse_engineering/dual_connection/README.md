# Dual Connection (Bluetooth Multipoint) Protocol Specification

## 1. Overview
Dual Connection allows Motorola Buds to maintain simultaneous active Bluetooth links with two paired host devices (e.g. PC and Smartphone), seamlessly switching audio based on incoming phone calls or media playback.

## 2. Command Flow & Opcodes
* `0x0406` (`1030` dec): `GET_DUAL_CONN_STATE` (Query whether multipoint is enabled)
* `0x0407` (`1031` dec): `SET_DUAL_CONN_STATE` (Enable or disable multipoint)
* `0x0408` (`1032` dec): `GET_DUAL_CONN_DEVICE` (Query connected peer device list / MACs)
* `0x0409` (`1033` dec): `DUAL_CONN_DEVICE_CHANGED` (Indication when a peer connects or disconnects)
* `0x040F` (`1039` dec): `DUAL_CONN_STATE_CHANGED` (Indication when multipoint toggle is modified)

## 3. Wire Packets

### 3.1 Toggle Multipoint State (`0x0407`)
* **Opcode:** `0x0407`
* **Message Type:** `0x80` (`CMD_REQ`)
* **Payload:** 1 byte:
  * `0x01`: Enable Dual Connection / Multipoint
  * `0x00`: Disable Dual Connection / Single Device Only
* **Full Frame Example (Enable):** `55 80 04 07 <seq> 00 01 01 <checksum>`

### 3.2 Peer Device List (`0x0408`)
* Returns an array of connected device entries, each containing:
  * 6-byte Bluetooth MAC address
  * Device name string (UTF-8)
  * Priority / Active streaming flag
