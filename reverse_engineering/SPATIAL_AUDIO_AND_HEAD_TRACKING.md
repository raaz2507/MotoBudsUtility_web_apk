# Spatial Audio and Head Tracking trace

## Findings

The official APK does not show Spatial Audio as only a web/app visual flag. It registers and issues a real earbud configuration command, while also following phone-side Dolby state.

### Earbud command path

1. `assets/buds_features.json` maps feature ID `106` to `spatial_audio` and `107` to `head_tracking`.
2. `ks.smali` registers `0x030A` as “get spatial audio state”, `0x030B` as “set spatial audio state”, and `0x0310` as “spatial audio state changed”.
3. `rs.smali` creates the state payload and calls its command sender with opcode `0x030B`.
4. `ym1.smali` resolves old/current GATT service UUIDs and binds characteristic fields; `rs.h` dispatches opcodes `0x030A`–`0x030F` through field `e`, mapped to `...9ff0`. The GATT write machinery is in `kp`.

`rs` state mapping:

| Selector in controller | Payload | Meaning established by adjacent state flow / enum |
|---:|---|---|
| 0 | `00 00` | Spatial Audio off |
| 1 | `01 00` | Spatial Audio on, Head Tracking off |
| 2 | `01 01` | Spatial Audio and Head Tracking on |

The enum `ng0` gives matching labels for unsupported states, Spatial supported/off, Spatial on/head tracking off, and Spatial on/head tracking on. This supports a control payload interpretation. It does not establish whether the earbud performs spatial audio DSP or merely stores/coordinates state.

### Phone / Dolby path

`g51` is the shared receiver logic inherited by `com.motorola.motobuds.dolby.DolbyHeadTrackingReceiver`. Its `updateHeadTracking` path:

- queries state through `t43` / `kg0`, whose URIs target `com.dolby.daxservice.dolbyprovider`;
- responds to `com.dolby.daxservice.ACTION_HEADTRACKING_UPDATED` (also declared in the app manifest);
- checks TWS connection state (`CONNECTED` is logged as value 2) and existing bud configuration;
- compares desired Spatial and Head Tracking flags with current bud configuration;
- writes a state reconciliation through the app's Dolby/config utility and verifies the resulting earbud config.

The code also examines active A2DP audio devices with Android `AudioManager`. No relevant call to the standard Android `Spatializer` API was found. Search results for generic sensors did not produce a path from a sensor measurement to this feature's `030B` writer.

## Model applicability: APK and Motorola support guidance

Feature 106 is listed for `XT2641-1` (internal `bass`, marketed `moto buds 2 plus`), `XT2441-1` (internal `flute`, `Moto Buds+`), and `XT2645-1` (`violin`). Feature 107 is listed only for `XT2645-1`. The manifest row explicitly labeled `moto buds bass` is `XT2443-1` / internal `guitar25` and does **not** list 106 or 107. The paired Windows device's friendly name does not prove the model ID, so applicability to that physical pair is UNKNOWN until device identity is read.

Motorola's [support guidance](https://en-us.support.motorola.com/app/answers/detail/a_id/179410/~/sound-settings-%7C-motobuds%2B%7C-motobuds) says Spatial Audio is supported on moto buds/moto buds bass (`XT2443-1`) and Head Tracking only on moto buds+ (`XT2441-1`). This conflicts with the APK manifest's omission of feature 106 on the `guitar25`/moto buds bass row. Keep both claims visible; manifest omission is not proof of unsupported hardware.

## Conclusion

**Likely combined control architecture, high confidence for the existence of both sides:** a phone-side Dolby DAX state/event controls an application reconciliation path, and the app sends a real Spatial/Head Tracking state command to earbuds over BLE GATT. **Processing location remains unknown:** this APK alone does not show whether spatial filtering is computed by the buds, a Dolby audio service, Motorola system audio, or a split pipeline. Standard Android Spatializer is not evidenced in the traced path.

## Do not conflate

- APK transport here: Android BLE GATT.
- Project's proven Windows transport: Classic Bluetooth RFCOMM channel 16.
- Custom service: `fc9d9fe0-4899-11ee-be56-0242ac120002` (legacy service `00009fe0-4899-11ee-be56-0242ac120002`).
- Outbound characteristic: this APK call-chain maps `030A`/`030B` to `fc9d9ff0`; the earlier `fc9d9ff2` note does not match `rs.h` dispatch. This static routing conflict is resolved in favor of `ff0`. A per-device GATT capture is still needed to confirm actual characteristic properties and device behavior. Do not treat either UUID as a Windows RFCOMM endpoint.

## Confidence

- `030A/030B/0310` registry labels: HIGH.
- `030B` two-byte state construction: HIGH for app code path.
- GATT service selection: HIGH.
- Outbound characteristic `ff0` dispatch mapping: HIGH from `rs.h` + `ym1` field binding; on-device GATT properties have not been captured.
- Dolby receiver/provider state reconciliation: HIGH that the code path exists.
- Actual audio DSP placement and head-pose data path: UNKNOWN.
- Feature support on current physical device: UNKNOWN until product model ID is confirmed.
