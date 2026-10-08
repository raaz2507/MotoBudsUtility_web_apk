# Find My Device (Ring Earbuds) Protocol Specification

## 1. Overview
Find My Earbuds plays a high-pitched chirping / pulsing alert tone on either or both earbuds to help locate misplaced buds.

## 2. Command Flow & Opcodes
* **Control Opcode:** `0x0405` (`1029` decimal, `FIND_MY_DEVICE`)
* **Status Indication Opcode:** `0x040E` (`1038` decimal, `FIND_DEVICE_STATE_NOTIF`)

## 3. Wire Packets

### 3.1 Ring Control Command
* **Opcode:** `0x0405`
* **Message Type:** `0x80` (`CMD_REQ`)
* **Payload:** 2 bytes `[left_flag, right_flag]`
  * `[0x01, 0x00]`: Ring Left Earbud only
  * `[0x00, 0x01]`: Ring Right Earbud only
  * `[0x01, 0x01]`: Ring Both Earbuds simultaneously
  * `[0x00, 0x00]`: Stop / Mute all ringing
* **Full Frame Example (Ring Left):** `55 80 04 05 <seq> 00 02 01 00 <checksum>`
* **Full Frame Example (Stop All):** `55 80 04 05 <seq> 00 02 00 00 <checksum>`

### 3.2 Ringing State Notification
* **Opcode:** `0x040E`
* **Message Type:** `0x04` (`CMD_IND`)
* **Payload:** `[left_ringing_status, right_ringing_status]`
  * Indicates active chirping or automated 2-minute safety timeout.

## 4. Safety Considerations
* The official app warns users not to ring earbuds while wearing them inside the ear.
* If wear sensors detect in-ear placement, ringing should be cautioned or muted to prevent hearing discomfort.
