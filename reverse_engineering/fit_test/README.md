# Fit Test (Ear-Canal Seal Test) Protocol Specification

## 1. Overview
The Fit Test plays an audio frequency sweep inside the user's ear canal while the feedback microphones measure acoustic seal quality to ensure maximum bass response and effective Active Noise Cancellation (ANC).

## 2. Command Flow & Opcodes
* **Start / Abort Opcode:** `0x0400` (`1024` decimal, `SET_FIT`)
* **Result / Indication Opcode:** `0x0401` (`1025` decimal, `FIT_STATUS_CHANGED`)

## 3. Wire Packets

### 3.1 Start Fit Test
* **Opcode:** `0x0400`
* **Message Type:** `0x80` (`CMD_REQ`)
* **Payload:** `0x01` (1 byte: `0x01` = Start test sweep, `0x00` = Abort test)
* **Full Frame:** `55 80 04 00 <seq> 00 01 01 <checksum>`

### 3.2 Abort Fit Test
* **Opcode:** `0x0400`
* **Message Type:** `0x80` (`CMD_REQ`)
* **Payload:** `0x00` (1 byte: Stop immediately)
* **Full Frame:** `55 80 04 00 <seq> 00 01 00 <checksum>`

### 3.3 Earbuds Result / Event
* **Opcode:** `0x0401`
* **Message Type:** `0x04` (`CMD_IND`) or `0x00` (`CMD_RESP`)
* **Payload:** `[left_result, right_result]` (2 bytes)
  * `left_result`: `0x01` = Good seal (Passed), `0x00` = Poor seal / adjust fit (Failed).
  * `right_result`: `0x01` = Good seal (Passed), `0x00` = Poor seal / adjust fit (Failed).

## 4. UI Implementation Details
In `MotoBudsUtility`:
* Triggered directly from `#fit-section` card in the dashboard.
* Dispatches `POST /api/control/fit` with JSON `{ action: "start" }` or `{ action: "stop" }`.
* Results display seal status badges for Left and Right earbuds.
