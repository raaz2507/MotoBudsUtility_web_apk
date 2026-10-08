# Moto Buds APK — consolidated protocol audit

## Scope

Static audit of the decoded package `com.motorola.motobuds` at `D:\moto buds\decomlie_moto_buds_apk`. The evidence tree was read only. No Bluetooth command was sent; no source, UI, Android code, or dependency was changed. The existing local RFCOMM implementation and live tests are kept as separate evidence and are not overwritten by this APK's different transport path.

The most useful source is `assets/buds_features.json`: it maps feature IDs to model-specific feature lists, service UUID triplets, gesture types, and selected model flags. Relevant implementation classes include `ks.smali` (opcode/name registry), `rs.smali` (GATT command dispatch and ANC/Spatial state construction), `ym1.smali` (GATT service/characteristic discovery and notifications), `kp.smali` (GATT writes), `g51.smali` / `com/motorola/motobuds/dolby/DolbyHeadTrackingReceiver.smali` (Dolby head-tracking state reconciliation), and `t43.smali` / `kg0.smali` (Dolby provider queries).

## Transport and packet boundary

The app has a real Android `BluetoothGatt` path. `yr.smali` calls `BluetoothDevice.connectGatt`; `ym1.onServicesDiscovered` resolves custom service/characteristic UUIDs; `rs` routes opcodes to GATT characteristics; and `kp` sets characteristic values/writes them. Incoming changed characteristics are handled by `ym1.onCharacteristicChanged` and passed into the response/config path. This command path is **BLE GATT**, not the Windows Classic RFCOMM channel-16 transport.

The APK's command registry in `ks.smali` names a common command family whose payloads are command-specific. `rs` creates outgoing `Lis` objects with type `0x80`, result `0`, sequence management, and payload. This is consistent with the common PDU concepts used in the existing RFCOMM implementation, but the APK call site writes through GATT. Do not equate GATT characteristic selection with RFCOMM channel 16 or COM6.

Service discovery in `ym1.smali` supports both:

| Service | Characteristics bound by the app |
|---|---|
| Legacy `00009fe0-4899-11ee-be56-0242ac120002` | `00009ff0`, `00009ff1`, `00009ff2`, `00009ff3` with the same base suffix |
| Current `fc9d9fe0-4899-11ee-be56-0242ac120002` | `fc9d9ff0`, `fc9d9ff1`, `fc9d9ff2`, `fc9d9ff3` |

**Outbound characteristic role resolved statically:** `rs.h` dispatches opcodes `0x030A`–`0x030F` (including Spatial Audio get/set) through `rs.e`, which `ym1` binds to `...9ff0`. `...9ff2` is bound to `rs.g` and handles other opcode groups. Earlier notes that named `...9ff2` as the outbound Spatial characteristic are superseded by this call-chain. The APK does not query the characteristic property bits; capture the actual GATT characteristics/properties on Android before implementing a client. No Windows GATT test is implied here.

## Command registry (static names from `ks.smali`)

The registry assigns names to command/request/event opcodes. It does **not** by itself specify request payloads or response field layouts.

| Area | Request / set / event opcode names | Payload details established by this audit |
|---|---|---|
| Basic identity/status | `0000` profile version; `0001` support features; `0002` support configurations; `0003` device name; `0004` hardware info; `0005` battery level; `0006` primary earbud; `0008` primary-earbud changed; `0009` battery level changed; `000A` earbuds color; `000B` list support info/configs; `000C` channel ID | Field-level battery/hardware decoding: UNKNOWN here; previous app/repository captures and live RFCOMM tests are separate evidence |
| Gestures / toggles | `0100` get toggle configs; `0101` get toggle config; `0102` set toggle config; `0105` toggle-config status changed; `0103` get demo state; `0104` set demo state; `0106` demo-state changed | Gesture value/action payloads and function ID dictionary: UNKNOWN in this registry |
| ANC / adaptation | `0200` get current ANC mode; `0201` set current ANC mode; `0202` get adaptation status; `0203` set adaptation status; `0204` ANC mode changed; `0205` adaptation status changed; `0206` set ear-canal state; `0207` ear-canal status indication | `rs` explicitly builds Spatial Audio `030B` payloads elsewhere. ANC payloads already source/live-verified in this project. Adaptation payload/meaning beyond the registry name: UNKNOWN |
| EQ | `0300` get EQ state; `0301` get available EQ sets; `0302` get EQ set; `0303` set EQ set; `0304` get user-set number of bands; `0305` get user-set config; `0306` set user-set config; `0307` EQ state changed; `0308` EQ set changed; `0309` EQ user bands changed | EQ command names are established; all preset numeric IDs and exact wire payload/band encoding are not established by the registry. The DB model stores custom settings as `ArrayList<Float>`; units/frequency/Q/wire packing remain UNKNOWN |
| Spatial / codec / latency | `030A` get Spatial Audio; `030B` set Spatial Audio; `030C` get Hi-Res; `030D` set Hi-Res; `030E` get Game Mode; `030F` set Game Mode; `0310` Spatial Audio state changed; `0311` Hi-Res state changed; `0312` Game Mode state changed; `0313` get Volume Boost; `0314` set Volume Boost; `0315` Volume Boost state changed | Spatial payloads are explicitly constructed in `rs`; other values are separately live/source verified in the current project. This registry adds reliable event names |
| Fit / in-ear / location | `0400` set fit; `0401` fit status changed; `0402` get in-ear detection; `0403` set in-ear detection; `0404` in-ear status changed; `0405` find my device; `040C` in-case status indication; `040D` in-ear detection notification; `040E` find-my-device state notification | Payloads: UNKNOWN from this registry |
| Dual connection / LE Audio | `0406` get Dual Connection state; `0407` set Dual Connection state; `0408` get Dual Connection device; `0409` Dual Connection device changed; `040A` get LE Audio state; `040B` set LE Audio state; `040F` Dual Connection state changed; `0410` LE Audio state changed | The command/event distinctions are established. Exact state values, peer payload format, and firmware requirements: UNKNOWN |

## Spatial Audio and Head Tracking conclusion

The app has an actual earbud-side state command and a phone/Dolby state path. `ks.smali` names `030A/030B/0310`; `rs.smali` maps Spatial states and invokes `030B`; `ym1`/`rs`/`kp` carry commands over GATT. `g51` reacts to Dolby head-tracking updates, queries Dolby state via `t43`, checks TWS connection/config state, and reconciles the desired Spatial/Head Tracking flags back to the earbuds through a config writer (`Log0.e`, which emits the `030B` state). The enum `ng0` distinguishes unsupported, Spatial supported/off, Spatial on/head tracking off, and Spatial on/head tracking on.

The `rs` implementation builds `030B` payloads:

| App state branch | Payload | Source meaning |
|---|---|---|
| state selector `0` | `00 00` | Spatial Audio off |
| state selector `1` | `01 00` | Spatial Audio on, Head Tracking off |
| state selector `2` | `01 01` | Spatial Audio on, Head Tracking on |

`030A` is registered as get/query and `0310` as state-changed event. The exact query/event payload decoding is UNKNOWN from this audit. The APK text describes Spatial Audio following phone movement. It queries external Dolby service/provider URIs and receives `com.dolby.daxservice.ACTION_HEADTRACKING_UPDATED`; it also checks active A2DP outputs. No direct `android.media.Spatializer` call was found in the app's relevant path. A generic `SensorManager` reference exists elsewhere in the APK but no call-chain link to this feature was established.

**Conclusion:** Combined state/control path: earbuds receive Spatial/Head Tracking enable state over Motorola GATT; handset-side Dolby service state is queried and gates/reconciles Head Tracking. The precise location of audio rendering and head-pose calculation is not proved by this APK alone. It is not justified to call the whole effect earbud DSP or standard Android Spatializer processing.

Detailed trace and limits: [Spatial Audio and Head Tracking](SPATIAL_AUDIO_AND_HEAD_TRACKING.md).

## Adaptive ANC / Adaptive Hearing

`buds_features.json` defines feature ID `105` as `adaptive_hearing`; English strings describe a personalized Active Noise Cancelling profile/test. Only `XT2443-1` guitar/guitar25 and `XT2645-1` violin advertise ID 105. The command registry separately exposes `0202/0203/0205` as adaptation-status get/set/change. The inspected code does not establish a definitive mapping from feature ID 105 or the UI workflow to those opcodes, nor does it establish a payload. Therefore **Adaptive ANC has not been protocol-verified**. Do not reuse ANC `0201` or infer a payload.

## EQ / Custom EQ

The opcode registry confirms preset and user/custom EQ operations (`0300`–`0309`). `EqualizerFragment` is the UI entry point and connects to a view model/`GeqView`; `EqualizerCustomSettings` persists a list of floats. This supports the existence of a multi-value custom EQ model, but not the exact number of bands, frequency list, dB scale, Q factor, or binary wire format. `0304` reads the user-set band count; `0305` reads user-set configuration; `0306` writes it. Specific preset names are UI/resource strings, not numeric protocol IDs unless a runtime mapping is traced. The custom EQ's exact model support is not fully established by the manifest (the manifest feature ID map has `default_equaliser`, not a separate custom-EQ feature flag).

## Gestures

The per-model manifest declares the gesture schema (`variant`, supported gesture `types`, `call_control_actions`, `none_supported`). `_meta` maps gesture type IDs: `0` single tap/press, `1` double, `2` triple, `3` long press, `4` nod, `5` shake, `6` long press both buds. The allowed types differ by model. The command registry names `0100`–`0102` as toggle-config get/set and `0105` as change notification, but this audit did not find a source-backed mapping from each action/function ID to operation names or an exact BLE gesture payload layout. The previous project's `0x0102` RFCOMM gesture structure remains separate evidence; do not silently assume the APK GATT payload bytes are identical.

## Dual Connection / Multipoint

The manifest maps feature ID `120` to `dual_connection`; many but not all model profiles list it. `BudsDetailFragment.setupDualConnectionSetting` checks the model feature before exposing the control; the localized UI string says it allows connecting a second device. Registry entries `0406/0407` get/set state and `0408/0409` get/device-changed plus `040F` state change. This is evidence of a real configuration/control path, not a feature implemented solely by a visual toggle. Exact payload and peer identity fields are UNKNOWN. No evidence establishes that Dual Connection is universally supported or purely a standard Bluetooth-profile behavior.

## Battery and device status

The registry explicitly names `0005` battery level and `0009` battery-level-changed, plus `0003` device name, `0004` hardware info, `0006/0008` primary-earbud get/change, `000A` color, `000B` support list/configs, and `000C` channel ID. This establishes that the APK protocol exposes these categories. The exact battery byte-to-left/right/case/charging mapping and detailed `0004` firmware/hardware fields are not decoded here. No firmware update workflow was inspected or documented (out of scope).

## Model capability matrix

`YES (manifest)` means the model's `feature_list` includes the mapped feature ID. `NO (manifest)` means absent from that feature list only; it is **not** a claim of hardware impossibility. Gesture shapes are declarations in the same JSON. The app's market-name rows show a potentially important identity mismatch: `XT2443-1` / internal `guitar25` is labeled `moto buds bass`, while `XT2641-1` / internal `bass` is labeled `moto buds 2 plus`. A Windows name `moto buds bass` does not identify which model-specific row applies without reading the product/model identifier from the device.

| Feature | XT2545-1 oboe / moto buds loop | XT2641-1 bass / moto buds 2 plus | XT2643-1 uke / moto buds 2 | XT2443-1 guitar / Moto Buds | XT2443-1 guitar25 / moto buds bass | XT2441-1 flute / Moto Buds+ | XT2645-1 violin | XT2643-2 uke_lite / buds 2 fusion |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ANC (104) | NO | YES | YES | YES | YES | YES | YES | YES |
| Adaptive Hearing (105) | NO | NO | NO | YES | YES | NO | YES | NO |
| Spatial Audio (106) | NO | YES | NO | NO | NO | YES | YES | NO |
| Head Tracking (107) | NO | NO | NO | NO | NO | NO | YES | NO |
| Hi-Res (109) | NO | YES | YES | YES | YES | YES | YES | YES |
| Game Mode (110) | YES | YES | YES | YES | YES | YES | YES | YES |
| Volume Boost (113) | NO | NO | YES | YES | YES | YES | YES | YES |
| Dual Connection (120) | YES | YES | YES | YES | YES | YES | YES | YES |
| EQ (108 default-equaliser) | NO | NO | NO | NO | NO | NO | YES | NO |
| Gesture config present | YES | YES | YES | YES | YES | YES | YES | YES |

Feature IDs/market mappings are from `assets/buds_features.json`; the values are app declarations. In particular, custom EQ may exist without feature ID 108; that ID is specifically named `default_equaliser`.

## Conflict with existing project notes

1. **Model name:** existing project notes identify `XT2641-1` as the target Moto Buds model, but this APK manifest calls it internal `bass` / market `moto buds 2 plus`. The APK explicitly labels `XT2443-1` internal `guitar25` as market `moto buds bass`; that row does not advertise Spatial Audio. Resolve the physical device's model ID before claiming APK support or absence for this user's buds.
2. **GATT characteristic:** static dispatch resolves the APK's outbound `030A`–`030F` path to `fc9d9ff0`; the device property bits and actual per-device behavior still need Android-side capture before implementing GATT.
3. **Transport:** earlier successful local tests establish Windows RFCOMM channel 16 and command behavior for this hardware. The APK also contains a distinct Android GATT control stack. These facts can coexist; APK GATT behavior must not be represented as proof that Windows RFCOMM uses that UUID/characteristic.

## Recommended minimum live tests (static audit first; no tests run here)

1. **Identify exact product model** from a source-backed hardware/device-info response or Motorola app model selection. Needed before applying the manifest matrix to `54:84:50:69:BB:9D`.
2. **Spatial Audio on a model supported by evidence:** first identify the exact hardware model. Motorola Support says Spatial Audio supports moto buds/moto buds bass XT2443-1 and Head Tracking supports only moto buds+ XT2441-1, while this APK's manifest omits feature 106 from its XT2443-1 `guitar25` row. Preserve that disagreement. If proceeding on Android, capture read-only characteristic properties and official-app `030A`/`030B`/`0310` behavior; do not try Head Tracking on Bass.
3. **Adaptive Hearing** only if target model feature 105 is confirmed: capture the official app's existing get/set/notification behavior around the test/apply flow, focusing on `0202/0203/0205` and actual serialized payload; do not guess a state write.
4. **Dual Connection** only if needed: one read-only `0406` and `0408` capture to establish state/peer payload, before a separate controlled write is considered.
5. **EQ detail** only if needed: capture available sets (`0301`), selected set (`0302`), custom band count/config reads (`0304/0305`) and state; no EQ write until exact band serializer is traced.

Do not repeat already verified RFCOMM/ANC/Game/Hi-Res/Volume/Battery/Gesture tests unless a specific APK-vs-device discrepancy needs resolution.
