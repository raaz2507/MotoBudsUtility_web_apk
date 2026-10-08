# Touch Gestures Protocol Specification

## 1. Overview
Motorola Buds support customizable capacitive touch sensor gestures on both left and right earbuds.

## 2. Command Flow & Opcodes
* `0x0100`: `GET_TOGGLE_CONFIGS` (Read all configured gestures)
* `0x0101`: `GET_TOGGLE_CONFIG` (Read gesture for specific bud and gesture type)
* `0x0102`: `SET_TOGGLE_CONFIG` (Configure a gesture mapping)
* `0x0105`: `TOGGLE_STATUS_CHANGED` (Unsolicited notification when user alters gesture on another device)

## 3. Wire Packets

### 3.1 Configure Gesture (`0x0102`)
* **Opcode:** `0x0102` (`258` decimal)
* **Message Type:** `0x80` (`CMD_REQ`)
* **Payload:** Exactly 3 bytes `[earbud, gesture_type, action_id]`

#### Field Values:
* **`earbud` (Byte 0):**
  * `0x00`: Left Earbud
  * `0x01`: Right Earbud
* **`gesture_type` (Byte 1):**
  * `0x00`: Single Tap (Often reserved for call answer/hangup or disabled)
  * `0x01`: Double Tap
  * `0x02`: Triple Tap
  * `0x03`: Touch & Hold (Long Press)
* **`action_id` (Byte 2):**
  * `0x00`: Disabled / No Action
  * `0x01`: Play / Pause Toggle
  * `0x02`: Next Track
  * `0x03`: Previous Track
  * `0x04`: Voice Assistant (Google Assistant, Siri, Copilot)
  * `0x05`: Volume Up
  * `0x06`: Volume Down
  * `0x07`: Cycle ANC Modes (Noise Cancellation &harr; Transparency)
  * `0x08`: Game Mode Toggle (Low Latency)

### 3.2 Wire Packet Example
Setting Right Earbud Double Tap to Next Track:
* Earbud: `0x01`
* Type: `0x01`
* Action: `0x02`
* Packet: `55 80 01 02 <seq> 00 03 01 01 02 <checksum>`
