const API_ROOT = "http://127.0.0.1:8765/api/control";

function isNative() {
	return typeof window !== "undefined" && window.Capacitor && typeof window.Capacitor.isNativePlatform === "function" && window.Capacitor.isNativePlatform();
}

function getNativePlugin() {
	return window.Capacitor?.Plugins?.MotoBudsNative;
}

async function request(path, options) {
	let response;
	try {
		response = await fetch(`${API_ROOT}${path}`, options);
	} catch {
		throw new Error("Cannot reach the Windows Bluetooth bridge. Start it with python windows/test.py.");
	}
	const result = await response.json();
	if (!response.ok) {
		const detail = result.details?.error?.message || result.details?.exchange?.response?.status;
		throw new Error(detail ? `${result.error} (${detail})` : result.error || `Bridge request failed (${response.status})`);
	}
	return result;
}

export async function ensureNativePermissions() {
	if (isNative()) {
		const plugin = getNativePlugin();
		if (plugin && typeof plugin.requestBluetoothPermissions === "function") {
			try {
				await plugin.requestBluetoothPermissions();
			} catch (e) {
				console.warn("Permission request error:", e);
			}
		}
	}
}

export async function getPairedBluetoothDevices() {
	if (isNative()) {
		const plugin = getNativePlugin();
		if (plugin && typeof plugin.getPairedDevices === "function") {
			return await plugin.getPairedDevices();
		}
	}
	return { devices: [] };
}

export async function connectNativeDevice(mac = null) {
	if (isNative()) {
		const plugin = getNativePlugin();
		if (!plugin) throw new Error("Native Bluetooth plugin not available.");
		return await plugin.connect(mac ? { mac } : {});
	}
	return { connected: true };
}

export async function readControlState() {
	if (isNative()) {
		const plugin = getNativePlugin();
		if (!plugin) throw new Error("Native Bluetooth plugin not available.");
		await ensureNativePermissions();
		return await plugin.readState();
	}
	return request("/state");
}

export async function setNoiseMode(mode) {
	if (isNative()) {
		const plugin = getNativePlugin();
		if (!plugin) throw new Error("Native Bluetooth plugin not available.");
		const modes = {
			off: [0x00, 0x00],
			anc: [0x01, 0x01],
			transparency: [0x02, 0x00],
			adaptive: [0x01, 0x01], // ANC mode with adaptation enabled
		};
		const payload = modes[mode] || [0x00, 0x00];
		
		if (mode === "adaptive") {
			// First activate ANC mode, then turn adaptation ON (0x0203 -> 1)
			await plugin.sendCommand({ opcode: 0x0201, payload });
			try { await plugin.sendCommand({ opcode: 0x0203, payload: [1] }); } catch {}
		} else {
			// Turn adaptation OFF (0x0203 -> 0), then apply target ANC mode (Off / Ambient / ANC)
			try { await plugin.sendCommand({ opcode: 0x0203, payload: [0] }); } catch {}
			await plugin.sendCommand({ opcode: 0x0201, payload });
		}
		return { mode, confirmed: true };
	}
	return request("/noise", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ mode }),
	});
}

export async function setAdaptiveHearing(enabled) {
	if (isNative()) {
		const plugin = getNativePlugin();
		if (!plugin) throw new Error("Native Bluetooth plugin not available.");
		if (enabled) {
			await plugin.sendCommand({ opcode: 0x0201, payload: [0x01, 0x01] });
			await plugin.sendCommand({ opcode: 0x0203, payload: [1] });
		} else {
			await plugin.sendCommand({ opcode: 0x0203, payload: [0] });
			await plugin.sendCommand({ opcode: 0x0201, payload: [0x01, 0x01] }); // Fallback to normal static ANC
		}
		return { enabled, confirmed: true };
	}
	return request("/noise", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ mode: enabled ? "adaptive" : "anc" }),
	});
}

export async function setGameMode(enabled) {
	if (isNative()) {
		const plugin = getNativePlugin();
		await plugin.sendCommand({ opcode: 0x030F, payload: [enabled ? 1 : 0] });
		return { enabled, confirmed: true };
	}
	return request("/game-mode", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ enabled }),
	});
}

export async function setHiRes(enabled) {
	if (isNative()) {
		const plugin = getNativePlugin();
		await plugin.sendCommand({ opcode: 0x030D, payload: [enabled ? 1 : 0] });
		return { enabled, confirmed: true };
	}
	return request("/hires", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ enabled }),
	});
}

export async function setVolBoost(enabled) {
	if (isNative()) {
		const plugin = getNativePlugin();
		await plugin.sendCommand({ opcode: 0x0314, payload: [enabled ? 1 : 0] });
		return { enabled, confirmed: true };
	}
	return request("/vol-boost", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ enabled }),
	});
}

export async function setSpatialAudio(enabled, headTracking = false) {
	if (isNative()) {
		const plugin = getNativePlugin();
		const payload = [enabled ? 1 : 0, headTracking ? 1 : 0];
		await plugin.sendCommand({ opcode: 0x030B, payload });
		return { enabled, head_tracking: headTracking, confirmed: true };
	}
	return request("/spatial-audio", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ enabled, head_tracking: headTracking }),
	});
}

export async function launchSpatialAudioSettings() {
	if (isNative()) {
		return { status: "Android audio processed natively by host Dolby Atmos engine." };
	}
	return request("/spatial-settings", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({}),
	});
}

export async function sendCustomEq(bands, presetId = 0x3F) {
	if (isNative()) {
		const plugin = getNativePlugin();
		// Build 173-byte IEEE 754 float little endian biquad buffer
		const buffer = new ArrayBuffer(173);
		const view = new DataView(buffer);
		view.setUint8(0, presetId & 0xFF);
		view.setFloat32(1, 0.0, true); // preamp
		view.setFloat32(5, 0.0, true); // postamp
		view.setInt32(9, 10, true);    // 10 bands

		const freqs = [32.0, 64.0, 125.0, 250.0, 500.0, 1000.0, 2000.0, 4000.0, 8000.0, 16000.0];
		for (let i = 0; i < 10; i++) {
			const offset = 13 + (i * 16);
			const gain = typeof bands[i] === "number" ? bands[i] : 0.0;
			view.setInt32(offset, 0, true);         // filter type 0
			view.setFloat32(offset + 4, gain, true); // gain dB
			view.setFloat32(offset + 8, freqs[i], true); // frequency
			view.setFloat32(offset + 12, 0.75, true);    // Q factor
		}
		const payloadBytes = Array.from(new Uint8Array(buffer));

		// 1. Send filter coefficients (0x0306)
		await plugin.sendCommand({ opcode: 0x0306, payload: payloadBytes });
		// 2. Activate preset profile on DSP (0x0303)
		await plugin.sendCommand({ opcode: 0x0303, payload: [presetId & 0xFF] });

		return { status: "success", preset_id: presetId, bands };
	}
	return request("/eq", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ bands, preset_id: presetId }),
	});
}

export async function sendGestureConfig(earbud, gestureType, functionId) {
	if (isNative()) {
		const plugin = getNativePlugin();
		await plugin.sendCommand({ opcode: 0x0102, payload: [earbud, gestureType, functionId] });
		return { status: "success", earbud, gesture_type: gestureType, function_id: functionId };
	}
	return request("/gesture", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ earbud, gesture_type: gestureType, function_id: functionId }),
	});
}

export async function setInEarDetection(enabled) {
	if (isNative()) {
		const plugin = getNativePlugin();
		await plugin.sendCommand({ opcode: 0x0403, payload: [enabled ? 1 : 0] });
		return { enabled, confirmed: true };
	}
	return request("/in-ear", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ enabled }),
	});
}

export async function sendFmd(left, right) {
	if (isNative()) {
		const plugin = getNativePlugin();
		await plugin.sendCommand({ opcode: 0x0405, payload: [left ? 1 : 0, right ? 1 : 0] });
		return { status: "success", left: Boolean(left), right: Boolean(right) };
	}
	return request("/fmd", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ left: left ? 1 : 0, right: right ? 1 : 0 }),
	});
}

export async function sendFitTest(start) {
	if (isNative()) {
		const plugin = getNativePlugin();
		const resp = await plugin.sendCommand({ opcode: 0x0400, payload: [start ? 1 : 0] });
		return { status: "success", running: Boolean(start), response: resp };
	}
	return request("/fit", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ enabled: start ? 1 : 0 }),
	});
}

export async function setDualConnection(enabled) {
	if (isNative()) {
		const plugin = getNativePlugin();
		await plugin.sendCommand({ opcode: 0x0407, payload: [enabled ? 1 : 0] });
		return { enabled, confirmed: true };
	}
	return request("/dual-conn", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ enabled }),
	});
}
