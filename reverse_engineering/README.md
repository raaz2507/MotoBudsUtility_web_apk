# Motorola Buds Protocol & Reverse Engineering Knowledge Base

> **Definitive, Self-Contained Engineering Reference**  
> All static analysis from `decomlie_moto_buds_apk` and live RFCOMM validation from `moto buds bass` (XT2443-1, FW: 4110) have been permanently consolidated into this directory.  
> **External dependencies on `decomlie_moto_buds_apk` are completely eliminated.** You may safely delete `decomlie_moto_buds_apk` at any time without losing any technical knowledge, protocol facts, or implementation specifications.

---

## Table of Contents & Documentation Map

| Specification Document | Scope & Contents |
|---|---|
| 📘 **[MASTER_PROTOCOL_REFERENCE.md](MASTER_PROTOCOL_REFERENCE.md)** | **Master Specification:** Complete PDU wire framing, Checksum algorithm, RFCOMM vs BLE GATT transports, full Opcode registry (`0x0000`–`0x0410`), hardware model capability matrix, and smali call graph. |
| 🎚️ **[eq/README.md](eq/README.md)** | **Equalizer (EQ):** Preset IDs (`0x01`–`0x04`, `0x3F`), 173-byte biquad filter coefficient buffer layout (`0x0306`), and the dual-opcode DSP activation rule (`0x0306` + `0x0303`). |
| 🎧 **[fit_test/README.md](fit_test/README.md)** | **Fit Test:** Ear-canal seal audio sweep test opcodes (`0x0400` / `0x0401`), payload formats, and microphone feedback response decoding. |
| 🔔 **[find_my_device/README.md](find_my_device/README.md)** | **Find My Device (Ring):** Opcodes (`0x0405` / `0x040E`), left/right ring bitmasks, safety timeouts, and acoustic alarm triggering. |
| 🛡️ **[adaptive_anc/README.md](adaptive_anc/README.md)** | **Noise Cancellation:** Standard ANC modes (`0x0201`), Adaptive ANC dynamic gain control (`0x0203`), and ear-canal calibration. |
| 👆 **[gestures/README.md](gestures/README.md)** | **Touch Gestures:** Opcode `0x0102`, 3-byte wire structure `[earbud, gesture_type, action_id]`, and complete action ID dictionary. |
| 🔋 **[battery_status/README.md](battery_status/README.md)** | **Battery & Info:** 6-byte battery payload layout (`0x0005`/`0x0009`), charging flags, hardware info (`0x0004`), and TWS master/slave handover (`0x0006`/`0x0008`). |
| 🌐 **[spatial_audio/README.md](spatial_audio/README.md)** | **Spatial Audio & Head Tracking:** BLE GATT characteristic mapping (`fc9d9ff0`), Motorola Dolby DAX service architecture, and host-side Windows APO / Android tablet spatial processing. |
| 🔀 **[dual_connection/README.md](dual_connection/README.md)** | **Dual Connection (Multipoint):** Opcodes `0x0406`–`0x0409`/`0x040F`, multipoint enable toggle, and peer device management. |
| 📑 **[APK_PROTOCOL_AUDIT.md](APK_PROTOCOL_AUDIT.md)** | Detailed audit report of the decompiled Android APK package `com.motorola.motobuds`. |
| 💻 **[MOTO_BUDS_DESKTOP_UTILITY_ANALYSIS.md](MOTO_BUDS_DESKTOP_UTILITY_ANALYSIS.md)** | Comparative analysis of the legacy `MotoBudsDesktopUtility` project: bugs, framing differences, and architecture audit. |
| 📊 **[CONSOLIDATED_FEATURE_AUDIT.md](CONSOLIDATED_FEATURE_AUDIT.md)** | Feature-by-feature verification audit table comparing static source evidence and live RFCOMM validation. |
| ✅ **[VERIFIED_FEATURES.md](VERIFIED_FEATURES.md)** | High-confidence verified capabilities list across desktop and mobile. |
| 🔍 **[UNKNOWN_FEATURES.md](UNKNOWN_FEATURES.md)** | Architectural edge cases and theoretical future capabilities. |

---

## Core Technical Summary

1. **Dual Transport:**
   * **Windows Desktop:** RFCOMM Channel `16` (`AF_BLUETOOTH`, `SOCK_STREAM`).
   * **Android Mobile:** BLE GATT Service `fc9d9fe0-4899-11ee-be56-0242ac120002`.
2. **Wire Framing:**
   * `[SOF: 0x55] [MsgType: 0x80/0x00/0x04] [Opcode: 2B BE] [Seq: 1B] [Len: 2B BE] [Payload: N Bytes] [Checksum: 1B]`.
3. **Hardware Model `XT2443-1` (moto buds bass):**
   * Active ANC, Transparency, Normal (`0x0201`).
   * 10-band Custom Biquad EQ (`0x0306` + `0x0303`).
   * Presets: Balanced (`1`), Bass Boost (`2`), Brilliant Treble (`3`), Vocal Boost (`4`), Custom (`0x3F`).
   * Game Mode Low Latency (`0x030F`).
   * Hi-Res LDAC (`0x030D`).
   * In-Ear Detection Auto-Pause (`0x0403`).
   * Fit Test (`0x0400`).
   * Ring Earbuds (`0x0405`).
   * Dual Connection Multipoint (`0x0407`).
   * Host Spatial Audio via Windows APO (Windows Sonic / Dolby Atmos) or tablet native Dolby Atmos.
