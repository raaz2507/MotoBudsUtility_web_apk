/**
 * Moto Buds RFCOMM & GATT Protocol Specifications
 * Strictly mapped and verified from APK protocol audits.
 */

export const OPCODES = Object.freeze({
	// Handshake & System Info
	HANDSHAKE_INIT: 0x0000,
	HANDSHAKE_CAPS: 0x000B,
	HANDSHAKE_START: 0x0010,
	GET_DEVICE_NAME: 0x0003,
	GET_HARDWARE_INFO: 0x0004,
	GET_BATTERY_STATE: 0x0005,
	BATTERY_EVENT: 0x0009,

	// Touch Gestures
	GET_GESTURES: 0x0100,
	SET_GESTURE: 0x0102,
	GESTURE_CHANGED: 0x0105,

	// Noise Control (ANC / Transparency / Normal)
	GET_NOISE_CONTROL: 0x0200,
	SET_NOISE_CONTROL: 0x0201,
	NOISE_CONTROL_EVENT: 0x0204,

	// Equalizer
	GET_EQ_STATE: 0x0300,
	GET_AVAILABLE_EQ_SETS: 0x0301,
	GET_EQ_SET: 0x0302,
	SET_EQ_SET: 0x0303,
	GET_USER_EQ_CONFIG: 0x0305,
	SET_USER_EQ_CONFIG: 0x0306,
	EQ_STATE_CHANGED: 0x0307,

	// Spatial Audio
	SPATIAL_AUDIO_GET: 0x030A,
	SPATIAL_AUDIO_SET: 0x030B,
	SPATIAL_AUDIO_EVENT: 0x0310,

	// Hi-Res Audio Mode
	HIRES_GET: 0x030C,
	HIRES_SET: 0x030D,
	HIRES_EVENT: 0x0311,

	// Gaming Mode (Low Latency)
	GAME_MODE_GET: 0x030E,
	GAME_MODE_SET: 0x030F,
	GAME_MODE_EVENT: 0x0312,

	// Volume Boost
	VOL_BOOST_GET: 0x0313,
	VOL_BOOST_SET: 0x0314,
	VOL_BOOST_EVENT: 0x0315,

	// Dual Connection (Multipoint)
	DUAL_CONN_GET: 0x0406,
	DUAL_CONN_SET: 0x0407,
	DUAL_CONN_EVENT: 0x040F,
});

export const NOISE_MODES = Object.freeze({
	OFF: { mode: "off", payload: [0x00, 0x00] },
	ANC: { mode: "anc", payload: [0x01, 0x01] },
	TRANSPARENCY: { mode: "transparency", payload: [0x02, 0x00] },
});

export const SPATIAL_PAYLOADS = Object.freeze({
	OFF: [0x00, 0x00],
	SPATIAL_ON: [0x01, 0x00],
	SPATIAL_AND_HEAD_TRACKING: [0x01, 0x01],
});

