# Spatial Audio & Head Tracking Protocol Specification

## 1. Overview & Transport
Motorola Buds implement Spatial Audio control across two distinct layers:
1. **Low-Level Hardware Command (BLE GATT):** Transmitted over Bluetooth Low Energy vendor service `fc9d9fe0-4899-11ee-be56-0242ac120002` (Outbound Characteristic `...9ff0`).
2. **High-Level Spatial Rendering (Host OS / Dolby DAX):** Rendered by the host device's audio processing engine, NOT by the earbud DSP on mainstream models.

## 2. Command Flow & Opcodes
* `0x030A` (`778` dec): `GET_SPATIAL_AUDIO`
* `0x030B` (`779` dec): `SET_SPATIAL_AUDIO`
* `0x0310` (`784` dec): `SPATIAL_AUDIO_CHANGED` (Indication)

## 3. BLE GATT Wire Framing
* **GATT Service:** `fc9d9fe0-4899-11ee-be56-0242ac120002` (Legacy: `00009fe0-4899-11ee-be56-0242ac120002`)
* **Outbound Characteristic:** `fc9d9ff0-4899-11ee-be56-0242ac120002` (`rs.e` dispatcher in smali)
* **Inbound Indication Characteristic:** `fc9d9ff3-4899-11ee-be56-0242ac120002` (`rs.h`)

### Set Spatial Audio Payload (`0x030B`)
Payload length: 2 bytes `[spatial_state, head_tracking_state]`
* `[0x00, 0x00]`: **Spatial Audio OFF**
* `[0x01, 0x00]`: **Spatial Audio ON, Head Tracking OFF** (Standard 3D Virtualization)
* `[0x01, 0x01]`: **Spatial Audio ON, Head Tracking ON** (Only supported on models with physical IMU: `XT2441-1` moto buds+)

## 4. Hardware Truth for `moto buds bass` (XT2443-1)
* **No On-Bud IMU / Gyroscope:** `XT2443-1` (`guitar25`) does not have the hardware sensors required for standalone head tracking.
* **Dolby DAX Integration:** In the Motorola Android ecosystem, Spatial Audio on XT2443-1 is managed by the phone's internal Dolby service (`com.dolby.daxservice`), communicating via `content://com.dolby.daxservice/` and broadcast `com.dolby.daxservice.ACTION_HEADTRACKING_UPDATED`.
* **Desktop & Cross-Platform Solution:**
  * On Windows, binaural spatialization is rendered by Windows Audio Processing Objects (APO) — **Windows Sonic for Headphones** or **Dolby Atmos for Headphones** (accessible via `ms-settings:sound`).
  * On Android tablets (e.g. Xiaomi Pad 6), it is rendered by the tablet's native Dolby Atmos / Spatializer system.
