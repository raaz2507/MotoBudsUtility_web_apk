# Equalizer (EQ) Protocol Specification

## 1. Overview
Motorola Buds support hardware DSP parametric equalization with both pre-programmed factory presets and a 10-band user customizable biquad peaking filter bank.

## 2. Command Flow & Opcodes
* `0x0300`: `GET_EQ_STATE` (Query current active preset)
* `0x0301`: `GET_AVAILABLE_EQ_SETS` (Query supported presets)
* `0x0302`: `GET_EQ_SET` (Query coefficients of a preset)
* `0x0303`: `SET_EQ_SET` (Select and activate an EQ preset / profile)
* `0x0304`: `GET_USER_BAND_COUNT` (Returns 10 bands)
* `0x0305`: `GET_USER_CONFIG` (Read active 173-byte custom filter coefficients)
* `0x0306`: `SET_USER_CONFIG` (Write 173-byte custom filter coefficients into DSP buffer)
* `0x0307`: `EQ_STATE_CHANGED`
* `0x0308`: `EQ_SET_CHANGED`
* `0x0309`: `EQ_USER_BANDS_CHANGED`

## 3. Presets and Profile IDs (`0x0303`)
Opcode `0x0303` sets the active DSP profile using a 1-byte payload:
* `0x01` (`1`): **Balanced** (Flat reference response)
* `0x02` (`2`): **Bass Boost** (Enhanced low frequencies < 250Hz)
* `0x03` (`3`): **Brilliant Treble** (Enhanced high frequencies > 4kHz)
* `0x04` (`4`): **Vocal Boost** (Enhanced mid-range clarity 500Hz - 2kHz)
* `0x3F` (`63`): **Custom EQ** (Engages the custom 10-band filter coefficients)

## 4. Custom Filter Buffer Layout (`0x0306`)
Total payload size: **173 bytes**, formatted in Little-Endian:

```
[0x3F]                  - 1 byte: Profile Index (0x3F)
[preamp: float32 LE]    - 4 bytes: Input Pre-Amp (default 0.0 dB)
[postamp: float32 LE]   - 4 bytes: Output Post-Amp (default 0.0 dB)
[band_count: int32 LE]  - 4 bytes: 10 bands (0x0A, 0x00, 0x00, 0x00)
[10 x Band Record]      - 160 bytes (10 bands * 16 bytes each)
```

Each 16-byte band record contains:
* `filter_type` (`int32 LE`): `0` (Peaking / Bell Biquad filter)
* `gain_db` (`float32 LE`): Gain in dB, valid range `[-6.0, +6.0]`
* `frequency` (`float32 LE`): Center frequency in Hz:
  * Band 0: `32.0 Hz`
  * Band 1: `64.0 Hz`
  * Band 2: `125.0 Hz`
  * Band 3: `250.0 Hz`
  * Band 4: `500.0 Hz`
  * Band 5: `1000.0 Hz`
  * Band 6: `2000.0 Hz`
  * Band 7: `4000.0 Hz`
  * Band 8: `8000.0 Hz`
  * Band 9: `16000.0 Hz`
* `q_factor` (`float32 LE`): Filter bandwidth Q: `0.75` (IEEE 754: `0x00 0x00 0x40 0x3F`)

## 5. Critical DSP Activation Rule
Sending `0x0306` alone only copies the coefficients into the uncommitted RAM buffer of the DSP. **To activate the custom audio filter on the earbuds, Opcode `0x0303` with payload `[0x3F]` must be dispatched immediately after `0x0306`!**

Without sending `0x0303` (`[0x3F]`), the DSP remains in bypass mode and no sound change will be heard.
