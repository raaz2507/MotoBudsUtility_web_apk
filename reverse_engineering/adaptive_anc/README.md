# Adaptive ANC & Noise Control Protocol Specification

## 1. Overview
Motorola Buds feature active noise cancellation with three primary operational modes as well as an adaptive noise control mode that dynamically adjusts cancellation attenuation based on ambient environmental acoustic levels.

## 2. Command Flow & Opcodes
* `0x0200`: `GET_ANC_MODE` (Query current active mode)
* `0x0201`: `SET_ANC_MODE` (Select ANC mode: Noise Cancellation, Transparency, or Off)
* `0x0202`: `GET_ADAPTATION_STATUS` (Query Adaptive ANC on/off state)
* `0x0203`: `SET_ADAPTATION_STATUS` (Toggle Adaptive ANC on/off)
* `0x0204`: `ANC_MODE_CHANGED` (Unsolicited notification when mode changed)
* `0x0205`: `ADAPTATION_STATUS_CHANGED` (Unsolicited notification when adaptation state changed)
* `0x0206`: `SET_EAR_CANAL_STATE` (Ear-canal personal calibration)
* `0x0207`: `EAR_CANAL_STATUS_IND` (Calibration feedback indication)

## 3. Wire Packets

### 3.1 Standard ANC Modes (`0x0201`)
* **Opcode:** `0x0201`
* **Message Type:** `0x80` (`CMD_REQ`)
* **Payload:** 2 bytes `[mode, sub_mode]`
  * `[0x01, 0x01]`: **Noise Cancellation (ANC ON)** — Full active phase-inversion cancellation.
  * `[0x02, 0x00]`: **Transparency / Ambient Mode** — Passes external speech and ambient sound through internal speakers.
  * `[0x00, 0x00]`: **Off / Normal Mode** — Passive isolation only (DSP cancellation disabled).

### 3.2 Adaptive ANC Control (`0x0203`)
* **Opcode:** `0x0203`
* **Message Type:** `0x80` (`CMD_REQ`)
* **Payload:** 1 byte:
  * `0x01`: Enable Adaptive ANC (Dynamically modulates cancellation gain in response to ambient noise).
  * `0x00`: Disable Adaptive ANC (Fixed maximum attenuation).
