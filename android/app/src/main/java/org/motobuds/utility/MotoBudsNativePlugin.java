package org.motobuds.utility;

import android.Manifest;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothManager;
import android.bluetooth.BluetoothSocket;
import android.content.Context;
import android.content.pm.PackageManager;
import android.os.Build;
import android.util.Log;
import androidx.core.app.ActivityCompat;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

import org.json.JSONArray;
import org.json.JSONException;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.lang.reflect.Method;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.Set;
import java.util.UUID;
import java.util.zip.CRC32;

@CapacitorPlugin(
    name = "MotoBudsNative",
    permissions = {
        @Permission(
            alias = "bluetooth",
            strings = {
                Manifest.permission.BLUETOOTH_SCAN,
                Manifest.permission.BLUETOOTH_CONNECT
            }
        )
    }
)
public class MotoBudsNativePlugin extends Plugin {

    private static final String TAG = "MotoBudsNative";
    private BluetoothSocket socket = null;
    private InputStream inputStream = null;
    private OutputStream outputStream = null;
    private BluetoothDevice connectedDevice = null;
    private int sequenceCounter = 0;

    private static final UUID MOTO_BUDS_UUID = UUID.fromString("fc9d9fe0-4899-11ee-be56-0242ac120002");
    private static final UUID MOTO_BUDS_SEC_UUID = UUID.fromString("df21fe2c-2515-4fdb-8886-f12c4d67927c");
    private static final UUID SPP_UUID = UUID.fromString("00001101-0000-1000-8000-00805F9B34FB");
    private static final int RFCOMM_PORT = 16;

    private boolean checkPermissions() {
        Context context = getContext();
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            boolean connectGranted = ActivityCompat.checkSelfPermission(context, Manifest.permission.BLUETOOTH_CONNECT) == PackageManager.PERMISSION_GRANTED;
            boolean scanGranted = ActivityCompat.checkSelfPermission(context, Manifest.permission.BLUETOOTH_SCAN) == PackageManager.PERMISSION_GRANTED;
            return connectGranted && scanGranted;
        }
        return ActivityCompat.checkSelfPermission(context, Manifest.permission.BLUETOOTH) == PackageManager.PERMISSION_GRANTED;
    }

    @PluginMethod
    public void requestBluetoothPermissions(PluginCall call) {
        if (checkPermissions()) {
            JSObject ret = new JSObject();
            ret.put("granted", true);
            call.resolve(ret);
            return;
        }

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            requestPermissionForAlias("bluetooth", call, "permissionCallback");
        } else {
            JSObject ret = new JSObject();
            ret.put("granted", true);
            call.resolve(ret);
        }
    }

    @PermissionCallback
    private void permissionCallback(PluginCall call) {
        if (checkPermissions()) {
            JSObject ret = new JSObject();
            ret.put("granted", true);
            call.resolve(ret);
        } else {
            call.reject("Nearby devices (Bluetooth) permission was denied by the user. Please allow it in App Settings.");
        }
    }

    private String getDeviceDisplayName(BluetoothDevice device) {
        if (device == null) return "Moto Buds";
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            try {
                String alias = device.getAlias();
                if (alias != null && !alias.trim().isEmpty()) {
                    return alias;
                }
            } catch (SecurityException ignored) {}
        }
        try {
            String name = device.getName();
            if (name != null && !name.trim().isEmpty()) {
                return name;
            }
        } catch (SecurityException ignored) {}
        return "Moto Buds";
    }

    @PluginMethod
    public void isAvailable(PluginCall call) {
        JSObject ret = new JSObject();
        ret.put("available", true);
        ret.put("hasPermission", checkPermissions());
        ret.put("connected", socket != null && socket.isConnected());
        if (connectedDevice != null) {
            try {
                ret.put("deviceName", getDeviceDisplayName(connectedDevice));
                ret.put("deviceAddress", connectedDevice.getAddress());
            } catch (SecurityException ignored) {}
        }
        call.resolve(ret);
    }

    @PluginMethod
    public void getPairedDevices(PluginCall call) {
        if (!checkPermissions()) {
            call.reject("Bluetooth permissions not granted.");
            return;
        }

        BluetoothManager bluetoothManager = (BluetoothManager) getContext().getSystemService(Context.BLUETOOTH_SERVICE);
        BluetoothAdapter adapter = bluetoothManager != null ? bluetoothManager.getAdapter() : BluetoothAdapter.getDefaultAdapter();

        if (adapter == null || !adapter.isEnabled()) {
            call.reject("Bluetooth adapter is not enabled.");
            return;
        }

        try {
            Set<BluetoothDevice> pairedDevices = adapter.getBondedDevices();
            JSArray devList = new JSArray();
            if (pairedDevices != null) {
                for (BluetoothDevice device : pairedDevices) {
                    JSObject devObj = new JSObject();
                    devObj.put("name", getDeviceDisplayName(device));
                    devObj.put("address", device.getAddress());
                    devList.put(devObj);
                }
            }
            JSObject ret = new JSObject();
            ret.put("devices", devList);
            call.resolve(ret);
        } catch (SecurityException e) {
            call.reject("SecurityException reading bonded devices: " + e.getMessage());
        }
    }

    @PluginMethod
    public void connect(PluginCall call) {
        if (!checkPermissions()) {
            Log.w(TAG, "Permissions not granted. Requesting now...");
            requestPermissionForAlias("bluetooth", call, "connectAfterPermission");
            return;
        }
        doConnect(call);
    }

    @PermissionCallback
    private void connectAfterPermission(PluginCall call) {
        if (!checkPermissions()) {
            call.reject("Bluetooth permission denied. Cannot scan or connect to Moto Buds.");
            return;
        }
        doConnect(call);
    }

    private synchronized BluetoothDevice connectDeviceInternal(String targetMac) throws Exception {
        BluetoothManager bluetoothManager = (BluetoothManager) getContext().getSystemService(Context.BLUETOOTH_SERVICE);
        BluetoothAdapter adapter = bluetoothManager != null ? bluetoothManager.getAdapter() : BluetoothAdapter.getDefaultAdapter();

        if (adapter == null || !adapter.isEnabled()) {
            throw new Exception("Bluetooth is turned OFF or unavailable.");
        }

        BluetoothDevice targetDevice = null;
        Set<BluetoothDevice> pairedDevices = adapter.getBondedDevices();
        if (pairedDevices != null) {
            for (BluetoothDevice device : pairedDevices) {
                String name = device.getName();
                String displayName = getDeviceDisplayName(device);
                String addr = device.getAddress();

                if (targetMac != null && addr.equalsIgnoreCase(targetMac)) {
                    targetDevice = device;
                    break;
                }

                String combined = ((name != null ? name : "") + " " + (displayName != null ? displayName : "")).toLowerCase();
                if (combined.contains("moto") || combined.contains("buds") || combined.contains("nehu")) {
                    targetDevice = device;
                    break;
                }
            }
        }

        if (targetDevice == null) {
            throw new Exception("No paired Moto Buds found. Please pair them in Android Settings first.");
        }

        if (socket != null) {
            try { socket.close(); } catch (Exception ignored) {}
            socket = null;
        }

        BluetoothSocket sock = null;
        Exception lastError = null;

        // Strategy 1: Official Moto Buds Insecure UUID
        try {
            sock = targetDevice.createInsecureRfcommSocketToServiceRecord(MOTO_BUDS_UUID);
            sock.connect();
            Log.i(TAG, "Connected via MOTO_BUDS_UUID insecure!");
        } catch (Exception e0) {
            lastError = e0;
            try { if (sock != null) sock.close(); } catch (Exception ignored) {}
            sock = null;
        }

        // Strategy 2: Official Moto Buds Secure UUID
        if (sock == null) {
            try {
                sock = targetDevice.createRfcommSocketToServiceRecord(MOTO_BUDS_UUID);
                sock.connect();
                Log.i(TAG, "Connected via MOTO_BUDS_UUID secure!");
            } catch (Exception e0b) {
                lastError = e0b;
                try { if (sock != null) sock.close(); } catch (Exception ignored) {}
                sock = null;
            }
        }

        // Strategy 3: Secondary Moto Buds UUID
        if (sock == null) {
            try {
                sock = targetDevice.createInsecureRfcommSocketToServiceRecord(MOTO_BUDS_SEC_UUID);
                sock.connect();
                Log.i(TAG, "Connected via MOTO_BUDS_SEC_UUID!");
            } catch (Exception e0c) {
                lastError = e0c;
                try { if (sock != null) sock.close(); } catch (Exception ignored) {}
                sock = null;
            }
        }

        // Strategy 4: Reflection Channel 16
        if (sock == null) {
            try {
                Method m = targetDevice.getClass().getMethod("createInsecureRfcommSocket", new Class[]{int.class});
                sock = (BluetoothSocket) m.invoke(targetDevice, RFCOMM_PORT);
                sock.connect();
                Log.i(TAG, "Connected via createInsecureRfcommSocket(16)!");
            } catch (Exception e1) {
                lastError = e1;
                try { if (sock != null) sock.close(); } catch (Exception ignored) {}
                sock = null;
            }
        }

        // Strategy 5: Standard SPP UUID fallback
        if (sock == null) {
            try {
                sock = targetDevice.createInsecureRfcommSocketToServiceRecord(SPP_UUID);
                sock.connect();
                Log.i(TAG, "Connected via SPP fallback!");
            } catch (Exception e3) {
                lastError = e3;
                try { if (sock != null) sock.close(); } catch (Exception ignored) {}
                sock = null;
            }
        }

        if (sock == null || !sock.isConnected()) {
            throw new Exception("RFCOMM socket connect failed: " + (lastError != null ? lastError.getMessage() : "Unknown error"));
        }

        socket = sock;
        inputStream = socket.getInputStream();
        outputStream = socket.getOutputStream();
        connectedDevice = targetDevice;

        performHandshake();
        return targetDevice;
    }

    private void doConnect(PluginCall call) {
        String targetMac = call.getString("mac", null);
        try {
            BluetoothDevice dev = connectDeviceInternal(targetMac);
            JSObject ret = new JSObject();
            ret.put("connected", true);
            ret.put("deviceName", getDeviceDisplayName(dev));
            ret.put("mac", dev.getAddress());
            call.resolve(ret);
        } catch (SecurityException se) {
            Log.e(TAG, "SecurityException: " + se.getMessage());
            call.reject("Bluetooth permission error: " + se.getMessage());
        } catch (Exception e) {
            socket = null;
            Log.e(TAG, "Connection failed: " + e.getMessage());
            call.reject("Failed to connect to Moto Buds: " + e.getMessage());
        }
    }

    private void performHandshake() {
        try {
            sendPacketInternal(0x0000, new byte[0]);
            Thread.sleep(150);
            sendPacketInternal(0x000B, new byte[]{(byte) 0xFC, (byte) 0xFF, (byte) 0x05, (byte) 0x00});
            Thread.sleep(150);
            sendPacketInternal(0x0010, new byte[0]);
            Thread.sleep(150);
        } catch (Exception ignored) {}
    }

    @PluginMethod
    public void disconnect(PluginCall call) {
        try {
            if (socket != null) {
                socket.close();
                socket = null;
            }
            connectedDevice = null;
            JSObject ret = new JSObject();
            ret.put("connected", false);
            call.resolve(ret);
        } catch (Exception e) {
            call.reject("Disconnect failed: " + e.getMessage());
        }
    }

    private static final byte[] HEAD = new byte[]{'H', 'E', 'A', 'D'};
    private static final byte[] TAIL = new byte[]{'T', 'A', 'I', 'L'};

    private byte[] createPacket(int opcode, byte[] payload) {
        int pLen = (payload != null) ? payload.length : 0;
        int totalLen = 8 + pLen;
        ByteBuffer buf = ByteBuffer.allocate(4 + 2 + 2 + 1 + 1 + 2 + 2 + pLen + 4 + 4);
        buf.order(ByteOrder.LITTLE_ENDIAN);

        buf.put(HEAD);                          // 4 bytes: HEAD
        buf.putShort((short) totalLen);          // 2 bytes: declared length (LE)
        buf.order(ByteOrder.BIG_ENDIAN);
        buf.putShort((short) opcode);            // 2 bytes: opcode (BE)
        buf.order(ByteOrder.LITTLE_ENDIAN);
        buf.put((byte) 128);                     // 1 byte: frame_type (0x80)
        buf.put((byte) 0);                       // 1 byte: result (0x00)
        buf.putShort((short) pLen);              // 2 bytes: payload length (LE)
        buf.putShort((short) sequenceCounter);   // 2 bytes: sequence (LE)
        if (pLen > 0) {
            buf.put(payload);
        }

        int dataLength = buf.position();
        byte[] dataForCrc = new byte[dataLength];
        System.arraycopy(buf.array(), 0, dataForCrc, 0, dataLength);

        CRC32 crc = new CRC32();
        crc.update(dataForCrc);
        long crcVal = crc.getValue();

        buf.putInt((int) crcVal);                // 4 bytes: CRC32 (LE)
        buf.put(TAIL);                          // 4 bytes: TAIL

        return buf.array();
    }

    private synchronized byte[] sendPacketInternal(int opcode, byte[] payload) throws Exception {
        if (socket == null || !socket.isConnected() || outputStream == null) {
            connectDeviceInternal(connectedDevice != null ? connectedDevice.getAddress() : null);
        }

        sequenceCounter = (sequenceCounter + 1) & 0xFFFF;
        byte[] frame = createPacket(opcode, payload);

        try {
            outputStream.write(frame);
            outputStream.flush();
        } catch (Exception writeErr) {
            Log.w(TAG, "Write error (" + writeErr.getMessage() + "), auto-reconnecting socket...");
            try { if (socket != null) socket.close(); } catch (Exception ignored) {}
            socket = null;
            connectDeviceInternal(connectedDevice != null ? connectedDevice.getAddress() : null);
            outputStream.write(frame);
            outputStream.flush();
        }

        // Read response: Collect bytes until HEAD...TAIL is found
        long startTime = System.currentTimeMillis();
        ByteArrayOutputStream responseBuffer = new ByteArrayOutputStream();
        byte[] temp = new byte[256];

        while (System.currentTimeMillis() - startTime < 600) {
            if (inputStream.available() > 0) {
                int read = inputStream.read(temp);
                if (read > 0) {
                    responseBuffer.write(temp, 0, read);
                    byte[] current = responseBuffer.toByteArray();
                    if (containsCompleteFrame(current, opcode)) {
                        return extractPayload(current, opcode);
                    }
                }
            } else {
                Thread.sleep(15);
            }
        }
        byte[] current = responseBuffer.toByteArray();
        return extractPayload(current, opcode);
    }

    private boolean containsCompleteFrame(byte[] data, int expectedOpcode) {
        if (data == null || data.length < 22) return false;
        for (int i = 0; i <= data.length - 22; i++) {
            if (data[i] == 'H' && data[i+1] == 'E' && data[i+2] == 'A' && data[i+3] == 'D') {
                int frameOpcode = ((data[i+6] & 0xFF) << 8) | (data[i+7] & 0xFF);
                int pLen = (data[i+10] & 0xFF) | ((data[i+11] & 0xFF) << 8);
                int totalExpected = 14 + pLen + 4 + 4;
                if (i + totalExpected <= data.length) {
                    int tailIdx = i + 14 + pLen + 4;
                    if (data[tailIdx] == 'T' && data[tailIdx+1] == 'A' && data[tailIdx+2] == 'I' && data[tailIdx+3] == 'L') {
                        if (frameOpcode == expectedOpcode || expectedOpcode == -1) {
                            return true;
                        }
                    }
                }
            }
        }
        return false;
    }

    private byte[] extractPayload(byte[] data, int expectedOpcode) {
        if (data == null || data.length < 22) return new byte[0];
        for (int i = 0; i <= data.length - 22; i++) {
            if (data[i] == 'H' && data[i+1] == 'E' && data[i+2] == 'A' && data[i+3] == 'D') {
                int frameOpcode = ((data[i+6] & 0xFF) << 8) | (data[i+7] & 0xFF);
                int pLen = (data[i+10] & 0xFF) | ((data[i+11] & 0xFF) << 8);
                int totalExpected = 14 + pLen + 4 + 4;
                if (i + totalExpected <= data.length) {
                    int tailIdx = i + 14 + pLen + 4;
                    if (data[tailIdx] == 'T' && data[tailIdx+1] == 'A' && data[tailIdx+2] == 'I' && data[tailIdx+3] == 'L') {
                        if (frameOpcode == expectedOpcode || expectedOpcode == -1) {
                            byte[] payload = new byte[pLen];
                            System.arraycopy(data, i + 14, payload, 0, pLen);
                            return payload;
                        }
                    }
                }
            }
        }
        return new byte[0];
    }

    @PluginMethod
    public void sendCommand(PluginCall call) {
        Integer opcode = call.getInt("opcode");
        if (opcode == null) {
            call.reject("opcode is required");
            return;
        }

        JSArray payloadArray = call.getArray("payload");
        byte[] payload = new byte[0];
        if (payloadArray != null) {
            try {
                payload = new byte[payloadArray.length()];
                for (int i = 0; i < payloadArray.length(); i++) {
                    payload[i] = (byte) payloadArray.getInt(i);
                }
            } catch (Exception e) {
                call.reject("Invalid payload array: " + e.getMessage());
                return;
            }
        }

        try {
            byte[] response = sendPacketInternal(opcode, payload);
            JSObject ret = new JSObject();
            ret.put("status", "success");
            ret.put("opcode", opcode);

            JSArray respBytes = new JSArray();
            for (byte b : response) {
                respBytes.put(b & 0xFF);
            }
            ret.put("responseBytes", respBytes);
            call.resolve(ret);
        } catch (Exception e) {
            call.reject("Command failed: " + e.getMessage());
        }
    }

    @PluginMethod
    public void readState(PluginCall call) {
        try {
            if (socket == null || !socket.isConnected()) {
                connect(call);
                return;
            }

            // 1. Read Battery (Opcode 0x0005)
            byte[] battResp = sendPacketInternal(0x0005, new byte[0]);
            JSObject battery = parseBattery(battResp);
            Thread.sleep(30);

            // 2. Read Noise Control (Opcode 0x0200)
            byte[] noiseResp = sendPacketInternal(0x0200, new byte[0]);
            JSObject noise = parseNoise(noiseResp, null);
            Thread.sleep(30);

            // 3. Read Game Mode (Opcode 0x030E)
            byte[] gameResp = sendPacketInternal(0x030E, new byte[0]);
            boolean game = parseSingleByte(gameResp);
            Thread.sleep(30);

            // 4. Read Hi-Res (Opcode 0x030C)
            byte[] hiresResp = sendPacketInternal(0x030C, new byte[0]);
            boolean hires = parseSingleByte(hiresResp);
            Thread.sleep(30);

            // 5. Read Volume Boost (Opcode 0x0313)
            byte[] volResp = sendPacketInternal(0x0313, new byte[0]);
            boolean vol = parseSingleByte(volResp);
            Thread.sleep(30);

            // 6. Read In-Ear (Opcode 0x0402)
            byte[] inearResp = sendPacketInternal(0x0402, new byte[0]);
            boolean inear = parseSingleByte(inearResp);
            Thread.sleep(30);

            // 7. Read Dual Conn (Opcode 0x0406)
            byte[] dualResp = sendPacketInternal(0x0406, new byte[0]);
            boolean dual = parseSingleByte(dualResp);

            JSObject state = new JSObject();
            state.put("device_name", getDeviceDisplayName(connectedDevice));
            state.put("bluetooth_address", connectedDevice != null ? connectedDevice.getAddress() : "");
            state.put("model_id", "XT2443-1");
            state.put("firmware_version", "4110");
            state.put("battery", battery);
            state.put("noise_control", noise);

            JSObject gameObj = new JSObject();
            gameObj.put("enabled", game);
            state.put("game_mode", gameObj);

            JSObject hiresObj = new JSObject();
            hiresObj.put("enabled", hires);
            state.put("hires", hiresObj);

            JSObject volObj = new JSObject();
            volObj.put("enabled", vol);
            state.put("vol_boost", volObj);

            JSObject inearObj = new JSObject();
            inearObj.put("enabled", inear);
            state.put("in_ear", inearObj);

            JSObject dualObj = new JSObject();
            dualObj.put("enabled", dual);
            state.put("dual_connection", dualObj);

            call.resolve(state);

        } catch (Exception e) {
            call.reject("Failed to read device state: " + e.getMessage());
        }
    }

    private JSObject parseBattery(byte[] payload) {
        JSObject b = new JSObject();
        b.put("left", null);
        b.put("right", null);
        b.put("case", null);
        b.put("charging_left", false);
        b.put("charging_right", false);
        b.put("charging_case", false);

        if (payload != null && payload.length >= 3) {
            int left = payload[0] & 0xFF;
            int right = payload[1] & 0xFF;
            int kase = payload[2] & 0xFF;

            b.put("left", (left & 0x7F) <= 100 ? (left & 0x7F) : null);
            b.put("right", (right & 0x7F) <= 100 ? (right & 0x7F) : null);
            b.put("case", (kase & 0x7F) <= 100 ? (kase & 0x7F) : null);
            b.put("charging_left", (left & 0x80) > 0);
            b.put("charging_right", (right & 0x80) > 0);
            b.put("charging_case", (kase & 0x80) > 0);
        }
        return b;
    }

    private JSObject parseNoise(byte[] payload, byte[] adaptPayload) {
        JSObject n = new JSObject();
        String mode = "off";
        int primary = 0;
        int sub = 0;
        boolean isAdaptive = false;

        if (adaptPayload != null && adaptPayload.length >= 1) {
            isAdaptive = (adaptPayload[0] & 0xFF) == 1;
        }

        if (payload != null && payload.length >= 2) {
            primary = payload[0] & 0xFF;
            sub = payload[1] & 0xFF;
            if (isAdaptive || (primary == 1 && sub == 2)) {
                mode = "adaptive";
            } else if (primary == 1 && sub == 1) {
                mode = "anc";
            } else if (primary == 2) {
                mode = "transparency";
            } else {
                mode = "off";
            }
        } else if (isAdaptive) {
            mode = "adaptive";
        }

        n.put("mode", mode);
        n.put("primary_mode", primary);
        n.put("anc_sub_mode", sub);
        n.put("is_adaptive", isAdaptive);
        return n;
    }

    private boolean parseSingleByte(byte[] payload) {
        if (payload != null && payload.length >= 1) {
            int val = payload[0] & 0xFF;
            return val == 1 || val == 0x19;
        }
        return false;
    }
}
