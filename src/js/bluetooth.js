const BRIDGE_URL = "http://127.0.0.1:8765/api";

async function request(path, options = {}) {
	const response = await fetch(`${BRIDGE_URL}${path}`, options);
	const result = await response.json();
	if (!response.ok) throw new Error(result.error || `Bridge request failed (${response.status})`);
	return result;
}

export function scanDevices() {
	return request("/scan", { method: "POST" });
}

export function connectDevice(address) {
	return request("/connect", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ address }),
	});
}

export function getWindowsBluetoothDevices() {
	return request("/windows-devices");
}

export function getWindowsBluetoothIdentity() {
	return request("/windows-identity");
}

export function getWindowsRfcommMapping() {
	return request("/rfcomm-mapping");
}

export function runGattDiagnostic() {
	return request("/gatt-diagnostic", { method: "POST" });
}

export function runBleDiscovery() {
	return request("/ble-discovery", { method: "POST" });
}
