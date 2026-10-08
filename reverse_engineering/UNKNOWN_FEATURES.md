# Open questions and unsupported conclusions

Unknowns are deliberately not filled from UI labels or plausible-looking bytes.

## Spatial Audio / Head Tracking

- Which model ID belongs to the physical PC-paired device; friendly name is insufficient.
- Whether the current device's manifest row supports feature 106. The APK labels XT2443-1/guitar25 as “moto buds bass” and omits 106; XT2641-1/internal “bass” is “moto buds 2 plus” and includes 106.
- Actual GATT property bits and device-side behavior for the APK's outbound Spatial route. Static APK dispatch maps `030A`–`030F` to `fc9d9ff0`; `fc9d9ff2` is not the outbound Spatial path in that dispatcher.
- Query `030A` and event `0310` payload format/semantics.
- Exact split of DSP/rendering between earbuds, Android audio path, and Dolby DAX. APK proves GATT state plus Dolby state coordination, not where the final samples are spatialized.
- Whether a non-Motorola Android phone can substitute for Motorola's Dolby DAX service. The app expects Dolby package/provider/action integration; compatibility elsewhere is unestablished.
- Actual head pose/orientation data producer, transport, and consumer. No relevant sensor-to-audio call chain was established.

## Dual Connection

- Payload values for get/set state, second-device identity format, and notification decoding for `0406`–`0409` / `040F`.
- Whether there are firmware-version constraints beyond model feature gating.
- Whether `0407` writes a boolean alone or state/config tuple.

## Adaptive ANC / Adaptive Hearing

- Whether feature ID 105 “adaptive_hearing” is implemented by the `0202`/`0203` adaptation-status commands.
- Payload and response fields for adaptation scheme/profile and `0205` event.
- Whether processing happens on buds, phone, or both. The labels describe a user hearing/ANC personalization test, but that is not enough to locate processing.

## EQ / Custom EQ

- Numeric preset IDs and model-specific preset-name mapping.
- Custom band count for each model at runtime; `0304` exists to query it.
- Band center frequencies, gain units/range, Q-factor, filter topology, byte order, and `0306` serialization.
- Exact meaning/field layout of `0307`, `0308`, `0309` events.

## Gestures

- Numeric function/action ID dictionary for playback, calls, assistant, ANC, volume, etc.
- Exact GATT `0102` payload/readback serialization and whether it matches the legacy RFCOMM three-field layout.
- Default gesture mapping by model and firmware.

## Battery / device status

- `0005` byte-to-left/right/case battery mapping, charging flags, and in-case/in-ear details.
- Full `0004` hardware-info decoding and which fields are firmware, serial, product/model ID.
- Notification timing/packing for `0009`, and whether case status is a separate `040C` event for all models.

## General protocol

- Per-characteristic properties and the precise GATT write/notification split need an Android-side capture. Do not infer this from UUID numbering.
- Applicability of each feature to the user's exact hardware/firmware is unknown until the model ID is identified.
- This audit does not decode firmware update behavior; firmware update remains out of scope.

## Minimum follow-up

1. Read an exact model/product ID from trusted device metadata.
2. If pursuing Spatial Audio, capture read-only GATT properties and official-app behavior on Android; static APK source maps outgoing Spatial opcodes to `ff0`, but feature applicability conflicts with the model manifest for XT2443-1 and needs careful evidence.
3. For model-declared Adaptive Hearing only, observe official app test/apply state and capture the named adaptation commands before considering any write.
