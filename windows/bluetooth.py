"""Read-only BLE discovery bridge for the local Windows test UI."""
import asyncio
import ctypes
import json
import os
import re
import subprocess
import threading
import uuid
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from bleak import BleakClient, BleakScanner
from rfcomm_control import (
    RfcommControlError,
    read_control_state,
    set_game_mode,
    set_hires,
    set_noise_mode,
    set_spatial_audio,
    set_vol_boost,
)


HOST = "127.0.0.1"
PORT = 8765
WEB_ORIGIN = "http://127.0.0.1:5173"
GATT_DIAGNOSTIC_TARGET_MAC = "54:84:50:69:BB:9D"
BLE_DISCOVERY_TARGET_NAME = "moto buds bass"
WINDOWS_IDENTITY_TARGET_INSTANCE = r"BTHENUM\DEV_54845069BB9D\9&2E5A28BA&0&BLUETOOTHDEVICE_54845069BB9D"
RFCOMM_MAPPING_TARGET_MAC = "54:84:50:69:BB:9D"
RFCOMM_MAPPING_SERVICE_GUID = "{FC9D9FE0-4899-11EE-BE56-0242AC120002}"
LEGACY_RFCOMM_CHANNEL = 16
MOTO_BUDS_SERVICE_UUIDS = {
    "fc9d9fe0-4899-11ee-be56-0242ac120002",
    "00009fe0-4899-11ee-be56-0242ac120002",
}

loop = None
discovered_devices = {}
connected_client = None
connected_address = None


async def scan_devices():
    global discovered_devices
    results = await BleakScanner.discover(timeout=8.0, return_adv=True)
    discovered_devices = {}
    devices = []
    for address, (device, advertisement) in results.items():
        discovered_devices[address] = device
        name = device.name or advertisement.local_name or ""
        service_uuids = advertisement.service_uuids or []
        devices.append({
            "address": address,
            "name": name,
            "rssi": advertisement.rssi,
            "service_uuids": service_uuids,
            "is_moto_buds": (
                "moto" in name.lower()
                or "buds" in name.lower()
                or bool(MOTO_BUDS_SERVICE_UUIDS.intersection(service_uuids))
            ),
        })
    devices.sort(key=lambda item: (not item["is_moto_buds"], item["name"].lower(), item["address"]))
    return {"devices": devices}


async def connect_and_inspect(address):
    global connected_client, connected_address
    device = discovered_devices.get(address)
    if device is None:
        raise ValueError("Device is not in the latest scan. Scan again first.")

    if connected_client is not None:
        await connected_client.disconnect()
        connected_client = None
        connected_address = None

    client = BleakClient(device, winrt={"use_cached_services": False})
    try:
        await client.connect()
        services = []
        for service in client.services:
            services.append({
                "uuid": service.uuid,
                "description": service.description,
                "characteristics": [
                    {"uuid": characteristic.uuid, "properties": list(characteristic.properties)}
                    for characteristic in service.characteristics
                ],
            })
    except Exception:
        if client.is_connected:
            await client.disconnect()
        raise
    connected_client = client
    connected_address = address
    return {"connected": True, "address": address, "services": services}


async def current_status():
    connected = connected_client is not None and connected_client.is_connected
    return {"connected": connected, "address": connected_address if connected else None}


def enumerate_windows_bluetooth_devices():
    """Read present Windows Bluetooth PnP devices and derive MACs from DEV IDs."""
    script = r"""
$devices = Get-CimInstance Win32_PnPEntity | Where-Object { $_.PNPClass -eq 'Bluetooth' -and $_.Present } | ForEach-Object {
    [pscustomobject]@{
        name = $_.Name
        status = $_.Status
        class = $_.PNPClass
        friendly_name = $_.Name
        instance_id = $_.PNPDeviceID
        hardware_ids = @($_.HardwareID)
    }
}
ConvertTo-Json -InputObject @($devices) -Depth 4 -Compress
"""
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    devices = json.loads(result.stdout)
    if isinstance(devices, dict):
        devices = [devices]

    for device in devices:
        hardware_ids = device.get("hardware_ids") or []
        if isinstance(hardware_ids, str):
            hardware_ids = [hardware_ids]
        device["hardware_ids"] = hardware_ids
        sources = [("Hardware ID", value) for value in hardware_ids]
        sources.append(("InstanceId", device.get("instance_id", "")))
        match = next(
            ((found, label, value)
             for label, value in sources
             if value and (found := re.search(r"DEV_([0-9A-Fa-f]{12})", value, re.IGNORECASE))),
            None,
        )
        device["mac"] = ":".join(match[0].group(1)[index:index + 2] for index in range(0, 12, 2)).upper() if match else None
        device["mac_source"] = f"{match[1]}: {match[2]}" if match else None
        device["is_moto_buds"] = "moto buds" in (device.get("friendly_name") or "").lower()
    return {"devices": devices}


def inspect_windows_bluetooth_identity():
    """Read the target PnP node, related same-address records, and BLE nodes."""
    script = r"""
$targetId = 'BTHENUM\DEV_54845069BB9D\9&2E5A28BA&0&BLUETOOTHDEVICE_54845069BB9D'
$targetMac = '54845069BB9D'
$propertyKeys = @(
    'DEVPKEY_Device_HardwareIds', 'DEVPKEY_Device_CompatibleIds', 'DEVPKEY_Device_Class',
    'DEVPKEY_Device_ClassGuid', 'DEVPKEY_Device_Service', 'DEVPKEY_Device_Parent',
    'DEVPKEY_Device_LocationInfo', 'DEVPKEY_Device_LocationPaths', 'DEVPKEY_Device_ContainerId',
    'DEVPKEY_Device_BaseContainerId', 'DEVPKEY_Device_Address', 'DEVPKEY_Device_EnumeratorName',
    'DEVPKEY_Device_Siblings', 'DEVPKEY_Device_Children', 'DEVPKEY_Device_BusReportedDeviceDesc',
    'DEVPKEY_DeviceInterface_FriendlyName', 'DEVPKEY_DeviceInterface_ClassGuid',
    'DEVPKEY_DeviceInterface_ReferenceString', 'DEVPKEY_Bluetooth_DeviceAddress',
    'DEVPKEY_Bluetooth_ServiceGUID', 'DEVPKEY_Bluetooth_DeviceFlags',
    'DEVPKEY_Bluetooth_ClassOfDevice', 'DEVPKEY_Bluetooth_DeviceVID',
    'DEVPKEY_Bluetooth_DevicePID', 'DEVPKEY_Bluetooth_DeviceVIDSource'
)
function Get-SelectedProperties($instanceId) {
    $result = @{}
    Get-PnpDeviceProperty -InstanceId $instanceId -ErrorAction SilentlyContinue | ForEach-Object {
        if ($propertyKeys -contains $_.KeyName) { $result[$_.KeyName] = $_.Data }
    }
    return $result
}
$targetDevice = Get-PnpDevice -InstanceId $targetId -ErrorAction SilentlyContinue
if (-not $targetDevice) { throw 'Target PnP instance was not found.' }
$targetProperties = Get-SelectedProperties $targetId
$targetContainer = [string]$targetProperties['DEVPKEY_Device_ContainerId']
$allDevices = Get-PnpDevice
$presentIds = @{}
Get-PnpDevice -PresentOnly | ForEach-Object { $presentIds[$_.InstanceId.ToUpperInvariant()] = $true }
$propertiesById = @{}
$propertiesById[$targetId] = $targetProperties
$initialCandidateDevices = @($allDevices | Where-Object {
    $_.InstanceId -match '(?i)54845069BB9D' -or
    $_.FriendlyName -match '(?i)^moto buds bass' -or
    $_.InstanceId -match '(?i)^BTHLE(DEVICE)?\\'
})
$childParentById = @{}
foreach ($candidate in $initialCandidateDevices) {
    if (-not $propertiesById.ContainsKey($candidate.InstanceId)) {
        $propertiesById[$candidate.InstanceId] = Get-SelectedProperties $candidate.InstanceId
    }
    $candidateProperties = $propertiesById[$candidate.InstanceId]
    $candidateAddress = ([string]$candidateProperties['DEVPKEY_Bluetooth_DeviceAddress']) -replace '[^0-9A-Fa-f]', ''
    $candidateContainer = [string]$candidateProperties['DEVPKEY_Device_ContainerId']
    $candidateIsRelated = ($candidate.InstanceId -match '(?i)54845069BB9D') -or
        ($candidateAddress -ieq $targetMac) -or
        ($targetContainer -and $candidateContainer -and ($candidateContainer -ieq $targetContainer)) -or
        ($candidate.FriendlyName -match '(?i)^moto buds bass')
    if ($candidateIsRelated) {
        foreach ($childId in @($candidateProperties['DEVPKEY_Device_Children'])) {
            if ($childId) { $childParentById[[string]$childId] = $candidate.InstanceId }
        }
    }
}
$childDevices = foreach ($childId in @($childParentById.Keys)) {
    $allDevices | Where-Object { $_.InstanceId -ieq $childId } | Select-Object -First 1
}
$candidateDevices = @($initialCandidateDevices) + @($childDevices)
foreach ($device in $candidateDevices) {
    if ($device -and -not $propertiesById.ContainsKey($device.InstanceId)) {
        $propertiesById[$device.InstanceId] = Get-SelectedProperties $device.InstanceId
    }
}
$related = @()
$bleRelated = @()
$directChildren = @()
foreach ($device in $candidateDevices) {
    if (-not $device) { continue }
    $properties = $propertiesById[$device.InstanceId]
    $deviceAddress = ([string]$properties['DEVPKEY_Bluetooth_DeviceAddress']) -replace '[^0-9A-Fa-f]', ''
    $container = [string]$properties['DEVPKEY_Device_ContainerId']
    $parent = [string]$properties['DEVPKEY_Device_Parent']
    $sameAddress = ($device.InstanceId -match '(?i)54845069BB9D') -or ($deviceAddress -ieq $targetMac)
    $sameContainer = $targetContainer -and $container -and ($container -ieq $targetContainer)
    $directChild = $parent -and ($parent -ieq $targetId)
    $childParent = $childParentById[$device.InstanceId]
    $childOfRelated = [bool]$childParent
    $nameRelated = $device.FriendlyName -match '(?i)^moto buds bass'
    if (-not ($sameAddress -or $sameContainer -or $directChild -or $childOfRelated -or $nameRelated)) { continue }
    $isBleNode = $device.InstanceId -match '(?i)^BTHLE(DEVICE)?\\'
    $propertyList = @($properties.GetEnumerator() | Where-Object { $_.Key -ne 'DEVPKEY_Device_Siblings' } | ForEach-Object { [pscustomobject]@{ name=$_.Key; value=$_.Value } })
    $record = [pscustomobject]@{
        name = $device.FriendlyName
        status = $device.Status
        class = $device.Class
        instance_id = $device.InstanceId
        present = $presentIds.ContainsKey($device.InstanceId.ToUpperInvariant())
        is_ble_node = [bool]$isBleNode
        relationship = @(
            if ($sameAddress) { 'same Bluetooth address / target MAC in instance ID' }
            if ($sameContainer) { 'same Container ID' }
            if ($directChild) { 'direct child of target PnP node' }
            if ($childOfRelated) { "child of related PnP record: $childParent" }
            if ($nameRelated) { 'Moto Buds PnP name' }
        ) -join '; '
        properties = $propertyList
    }
    $related += $record
    if ($directChild) { $directChildren += $record }
    $genericGatt = ($properties['DEVPKEY_Device_CompatibleIds'] -join ';') -match '(?i)GenericATTService|GATT|Generic Attribute'
    $gattName = $device.FriendlyName -match '(?i)GATT|Generic Attribute|Bluetooth LE'
    if ($isBleNode -or $genericGatt -or $gattName) { $bleRelated += $record }
}
$targetPropertiesList = @($targetProperties.GetEnumerator() | Where-Object { $_.Key -ne 'DEVPKEY_Device_Siblings' } | ForEach-Object { [pscustomobject]@{ name=$_.Key; value=$_.Value } })
[pscustomobject]@{
    target = [pscustomobject]@{
        name = $targetDevice.FriendlyName
        status = $targetDevice.Status
        class = $targetDevice.Class
        instance_id = $targetDevice.InstanceId
        present = $presentIds.ContainsKey($targetDevice.InstanceId.ToUpperInvariant())
        properties = $targetPropertiesList
    }
    related_devices = @($related)
    direct_children = @($directChildren)
    ble_gatt_related_devices = @($bleRelated)
} | ConvertTo-Json -Depth 8 -Compress
"""
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        check=True,
        capture_output=True,
        text=True,
        timeout=75,
    )
    data = json.loads(result.stdout)
    if isinstance(data, list):
        data = data[0] if data else {}
    for key in ("related_devices", "direct_children", "ble_gatt_related_devices"):
        unique = {}
        for item in data.get(key, []):
            unique.setdefault(item.get("instance_id", "").casefold(), item)
        data[key] = list(unique.values())
    data["classic_mac"] = GATT_DIAGNOSTIC_TARGET_MAC
    data["ble_identity_verified"] = any(
        item.get("is_ble_node") and item.get("present")
        for item in data.get("ble_gatt_related_devices", [])
    )
    data["device_interface_properties"] = [
        item for item in data.get("target", {}).get("properties", [])
        if item.get("name", "").startswith("DEVPKEY_DeviceInterface_")
    ]
    data["device_interface_info"] = (
        "PnP interface properties available"
        if data["device_interface_properties"] else
        "Get-PnpDevice returned the devnode; no device-interface path/property was exposed for this instance."
    )
    data["evidence_status"] = (
        "Related BLE/GATT PnP node found; inspect its identifiers before any connection."
        if data["ble_identity_verified"] else
        "Windows PnP does not expose a verified BLE identity for this device"
    )
    for record in data.get("related_devices", []):
        props = {item["name"]: item.get("value") for item in record.get("properties", [])}
        service_guid = str(props.get("DEVPKEY_Bluetooth_ServiceGUID") or "").strip("{}")
        record["matches_known_moto_service_uuid"] = service_guid.casefold() in MOTO_BUDS_SERVICE_UUIDS
    return data


def inspect_windows_rfcomm_mapping():
    """Read PnP service and serial-port metadata; never opens a port or socket."""
    script = r"""
$serviceGuid = 'FC9D9FE0-4899-11EE-BE56-0242AC120002'
$targetMac = '54845069BB9D'
$allPresent = @(Get-PnpDevice -PresentOnly -ErrorAction Stop)
$candidates = @($allPresent | Where-Object {
    $_.InstanceId -match '(?i)54845069BB9D' -or
    $_.InstanceId -match ('(?i)' + [regex]::Escape($serviceGuid)) -or
    $_.FriendlyName -match '(?i)moto buds bass|SPP_MOBILE'
})
$records = foreach ($device in $candidates) {
    $properties = @()
    Get-PnpDeviceProperty -InstanceId $device.InstanceId -ErrorAction SilentlyContinue | ForEach-Object {
        if ($_.KeyName -match '^DEVPKEY_(Device_(HardwareIds|CompatibleIds|Parent|ContainerId|BaseContainerId|Service|EnumeratorName|LocationInfo|LocationPaths|BusReportedDeviceDesc)|Bluetooth_(DeviceAddress|ServiceGUID))$' -or
            $_.KeyName -match '(?i)RFCOMM.*(channel|port)|(channel|port).*RFCOMM') {
            $properties += [pscustomobject]@{ name=$_.KeyName; value=$_.Data }
        }
    }
    $id = [string]$device.InstanceId
    $name = [string]$device.FriendlyName
    $guidValues = @($properties | Where-Object { $_.name -match '(?i)Bluetooth.*ServiceGUID|Service.*GUID' } | ForEach-Object { [string]$_.value })
    $isTargetMac = $id -match ('(?i)' + $targetMac)
    $hasServiceGuid = (($id -match ('(?i)' + [regex]::Escape($serviceGuid))) -or
        (($guidValues -join ';') -match ('(?i)' + [regex]::Escape($serviceGuid))))
    $comMatch = [regex]::Match($name, '\((COM\d+)\)', 'IgnoreCase')
    $channelEvidence = @($properties | Where-Object { $_.name -match '(?i)RFCOMM.*(channel|port)|(channel|port).*RFCOMM' })
    [pscustomobject]@{
        name = $name
        status = $device.Status
        class = $device.Class
        instance_id = $id
        is_target_mac_record = [bool]$isTargetMac
        contains_spp_service_guid = [bool]$hasServiceGuid
        com_port = $(if ($comMatch.Success) { $comMatch.Groups[1].Value } else { $null })
        properties = @($properties)
        channel_property_evidence = @($channelEvidence)
    }
}
[pscustomobject]@{ devices=@($records) } | ConvertTo-Json -Depth 8 -Compress
"""
    native_service_discovery = inspect_windows_rfcomm_service_api()
    com_native_service_discovery = inspect_windows_rfcomm_service_api(
        "{00001101-0000-1000-8000-00805F9B34FB}"
    )
    pnp_error = None
    pnp_fallback_error = None
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            check=False,
            capture_output=True,
            text=True,
            timeout=40,
        )
        if result.returncode != 0:
            pnp_error = (result.stderr or result.stdout or f"PowerShell exited with code {result.returncode}").strip()
        pnp_source = "Get-PnpDevice/Get-PnpDeviceProperty"
        if pnp_error:
            pnp_fallback_error = pnp_error
            devices = _query_rfcomm_pnp_with_pnputil()
            pnp_source = "pnputil /enum-devices XML fallback"
            if devices:
                pnp_error = None
        else:
            data = json.loads(result.stdout) if result.stdout.strip() else {}
            devices = data.get("devices", []) if isinstance(data, dict) else []
    except subprocess.CalledProcessError as error:
        details = (error.stderr or error.stdout or str(error)).strip()
        return {
            "status": "windows_query_failed",
            "device_name": "moto buds bass",
            "mac": RFCOMM_MAPPING_TARGET_MAC,
            "spp_service_found": None,
            "service_guid": RFCOMM_MAPPING_SERVICE_GUID,
            "rfcomm_com_found": None,
            "com_port": None,
            "rfcomm_channel_found": False,
            "rfcomm_channel": None,
            "channel_evidence_source": "Windows PnP query failed; no channel properties were inspected.",
            "legacy_known_rfcomm_channel": LEGACY_RFCOMM_CHANNEL,
            "com_and_spp_share_container": None,
            "com_service_guid": None,
            "explicit_com_rfcomm_relationship": "unknown",
            "evidence": [],
            "query_error": details,
            "recommended_next_step": "Run the diagnostic in a Windows session where Get-PnpDevice and Get-PnpDeviceProperty can read present device properties.",
            "native_service_discovery": native_service_discovery,
            "com_native_service_discovery": com_native_service_discovery,
        }
    except Exception as error:
        return {
            "status": "windows_query_failed",
            "device_name": "moto buds bass",
            "mac": RFCOMM_MAPPING_TARGET_MAC,
            "spp_service_found": None,
            "service_guid": RFCOMM_MAPPING_SERVICE_GUID,
            "rfcomm_com_found": None,
            "com_port": None,
            "rfcomm_channel_found": False,
            "rfcomm_channel": None,
            "channel_evidence_source": "Windows PnP query failed; no channel properties were inspected.",
            "legacy_known_rfcomm_channel": LEGACY_RFCOMM_CHANNEL,
            "com_and_spp_share_container": None,
            "com_service_guid": None,
            "explicit_com_rfcomm_relationship": "unknown",
            "evidence": [],
            "query_error": str(error),
            "recommended_next_step": "Run the diagnostic in a Windows session where Get-PnpDevice and Get-PnpDeviceProperty can read present device properties.",
            "native_service_discovery": native_service_discovery,
            "com_native_service_discovery": com_native_service_discovery,
        }

    spp_devices = [device for device in devices if device.get("contains_spp_service_guid")]
    mac_devices = [device for device in devices if device.get("is_target_mac_record")]
    com_devices = [
        device for device in devices
        if device.get("com_port") and device.get("is_target_mac_record")
    ]
    channel_evidence = [
        entry
        for device in devices
        for entry in device.get("channel_property_evidence", [])
    ]
    discovered_channel = None
    for entry in channel_evidence:
        try:
            discovered_channel = int(entry.get("value"))
            break
        except (TypeError, ValueError):
            continue

    evidence = []
    for device in spp_devices + com_devices:
        evidence.append({
            "device_name": device.get("name"),
            "instance_id": device.get("instance_id"),
            "status": device.get("status"),
            "class": device.get("class"),
            "properties": device.get("properties", []),
        })
    def property_value(device, name):
        return next((
            prop.get("value") for prop in device.get("properties", [])
            if prop.get("name", "").casefold() == name.casefold()
        ), None)

    spp_container_ids = {
        str(property_value(device, "DEVPKEY_Device_ContainerId")).casefold()
        for device in spp_devices
        if property_value(device, "DEVPKEY_Device_ContainerId")
    }
    com_container_match = any(
        str(property_value(device, "DEVPKEY_Device_ContainerId")).casefold() in spp_container_ids
        for device in com_devices
        if property_value(device, "DEVPKEY_Device_ContainerId")
    )
    com_service_guid = property_value(com_devices[0], "DEVPKEY_Bluetooth_ServiceGUID") if com_devices else None
    native_endpoints = native_service_discovery.get("results", [])
    native_rfcomm_endpoint = next(
        (item for item in native_endpoints if item.get("protocol") == "RFCOMM"),
        None,
    )
    reported_channel = (
        native_rfcomm_endpoint.get("rfcomm_channel") if native_rfcomm_endpoint
        else discovered_channel
    )
    reported_channel_source = (
        native_rfcomm_endpoint.get("evidence_source") if native_rfcomm_endpoint
        else "Get-PnpDeviceProperty on target SPP/COM devnodes; no RFCOMM channel/port property was returned."
        if discovered_channel is None else channel_evidence
    )
    com_native_endpoints = com_native_service_discovery.get("results", [])
    if not com_devices:
        com_relation_detail = "No target-MAC RFCOMM COM PnP record was found."
    elif len(com_native_endpoints) > 1:
        com_relation_detail = (
            "COM6 reports the standard serial ServiceGUID, but Windows SDP returned multiple service records and channels for that UUID; "
            "Windows did not identify which record backs COM6 or map it to the custom SPP endpoint."
        )
    elif com_service_guid and str(com_service_guid).strip("{}").casefold() != RFCOMM_MAPPING_SERVICE_GUID.strip("{}").casefold():
        com_relation_detail = (
            "COM6 and the custom SPP record have different ServiceGUIDs; a shared Container ID does not establish that COM6 represents the custom endpoint."
        )
    else:
        com_relation_detail = "Windows metadata did not explicitly map the COM port to the custom SPP RFCOMM channel."
    explicit_relationship = "unknown"
    if discovered_channel is not None:
        for device in com_devices:
            props = device.get("properties", [])
            has_matching_channel = any(
                re.search(r"(?i)RFCOMM.*(channel|port)|(channel|port).*RFCOMM", prop.get("name", ""))
                and str(prop.get("value")) == str(discovered_channel)
                for prop in props
            )
            has_matching_service = any(
                prop.get("name", "").casefold() == "devpkey_bluetooth_serviceguid"
                and str(prop.get("value", "")).strip("{}").casefold()
                    == RFCOMM_MAPPING_SERVICE_GUID.strip("{}").casefold()
                for prop in props
            )
            if has_matching_channel and has_matching_service:
                explicit_relationship = "yes"
                break

    return {
        "status": "inspection_complete" if pnp_error is None else "windows_access_denied" if _looks_like_access_denied(pnp_error) else "pnp_query_failed",
        "device_name": "moto buds bass",
        "mac": RFCOMM_MAPPING_TARGET_MAC,
        "spp_service_found": bool(spp_devices),
        "service_guid": RFCOMM_MAPPING_SERVICE_GUID,
        "rfcomm_com_found": bool(com_devices),
        "com_port": com_devices[0].get("com_port") if com_devices else None,
        "rfcomm_channel_found": reported_channel is not None,
        "rfcomm_channel": reported_channel,
        "channel_evidence_source": reported_channel_source,
        "legacy_known_rfcomm_channel": LEGACY_RFCOMM_CHANNEL,
        "com_and_spp_share_container": com_container_match if (com_devices and spp_devices) else None,
        "com_service_guid": com_service_guid,
        "explicit_com_rfcomm_relationship": explicit_relationship,
        "com_relation_detail": com_relation_detail,
        "legacy_channel_matches_windows": (
            native_rfcomm_endpoint.get("rfcomm_channel") == LEGACY_RFCOMM_CHANNEL
            if native_rfcomm_endpoint else None
        ),
        "native_service_discovery": native_service_discovery,
        "com_native_service_discovery": com_native_service_discovery,
        "evidence": evidence,
        "channel_property_evidence": channel_evidence,
        "related_pnp_records": mac_devices,
        "pnp_source": pnp_source,
        "pnp_query_error": pnp_error,
        "pnp_fallback_error": pnp_fallback_error,
        "recommended_next_step": (
            "The custom ServiceGUID resolves through Windows SDP to channel 16, matching the legacy-known value. A later, separately authorized RFCOMM test can use this verified custom-service mapping; keep COM6 as a separate endpoint."
            if native_rfcomm_endpoint else
            "Windows native service discovery did not return an RFCOMM channel for this ServiceGUID. Stop here; do not infer a relationship from COM6 or legacy channel 16."
        ),
    }


def _query_rfcomm_pnp_with_pnputil():
    """Read only the target and its two relevant service IDs using PnPUtil XML."""
    queries = (
        ["/instanceid", WINDOWS_IDENTITY_TARGET_INSTANCE],
        ["/deviceid", rf"BTHENUM\{RFCOMM_MAPPING_SERVICE_GUID}"],
        ["/deviceid", r"BTHENUM\{00001101-0000-1000-8000-00805F9B34FB}"],
    )
    devices_by_id = {}
    for query in queries:
        result = subprocess.run(
            ["pnputil", "/enum-devices", *query, "/properties", "/format", "xml"],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
        root = ET.fromstring(result.stdout)
        for node in root.findall("./Device"):
            instance_id = node.get("InstanceId", "")
            properties = {}
            for prop in node.findall("./Properties/Property"):
                values = [value.text or "" for value in prop.findall("Value")]
                properties[prop.get("Key", "")] = values if prop.get("Type") == "StringList" else (values[0] if values else None)
            friendly_name = properties.get("DEVPKEY_Device_FriendlyName") or node.findtext("DeviceDescription", "")
            address = str(properties.get("DEVPKEY_Bluetooth_DeviceAddress") or "")
            normalized_address = re.sub(r"[^0-9A-Fa-f]", "", address or instance_id)
            is_target = RFCOMM_MAPPING_TARGET_MAC.replace(":", "").casefold() in normalized_address.casefold()
            service_guid = str(properties.get("DEVPKEY_Bluetooth_ServiceGUID") or "")
            has_spp_guid = (
                RFCOMM_MAPPING_SERVICE_GUID.strip("{}").casefold() in instance_id.casefold()
                or RFCOMM_MAPPING_SERVICE_GUID.strip("{}").casefold() in service_guid.casefold()
            )
            com_match = re.search(r"\((COM\d+)\)", friendly_name, re.IGNORECASE)
            selected_properties = [
                {"name": key, "value": value}
                for key, value in properties.items()
                if key.startswith("DEVPKEY_Device_") or key.startswith("DEVPKEY_Bluetooth_")
            ]
            devices_by_id[instance_id.casefold()] = {
                "name": friendly_name,
                "status": node.findtext("Status"),
                "class": node.findtext("ClassName"),
                "instance_id": instance_id,
                "is_target_mac_record": is_target,
                "contains_spp_service_guid": has_spp_guid,
                "com_port": com_match.group(1) if com_match else None,
                "properties": selected_properties,
                "channel_property_evidence": [],
                "container_id": properties.get("DEVPKEY_Device_ContainerId"),
            }
    return list(devices_by_id.values())


def inspect_windows_rfcomm_service_api(service_uuid=RFCOMM_MAPPING_SERVICE_GUID):
    """Run native service enumeration and keep API failures in the diagnostic result."""
    try:
        return _inspect_windows_rfcomm_service_api(service_uuid)
    except Exception as error:
        return {
            "status": "access_denied" if _looks_like_access_denied(str(error)) else "query_failed",
            "api": "WSALookupServiceBeginW/NextW (NS_BTH SDP)",
            "service_uuid": service_uuid,
            "bluetooth_address": RFCOMM_MAPPING_TARGET_MAC,
            "error": str(error),
            "error_name": None,
            "records_returned": 0,
            "endpoint_count": 0,
            "target_endpoints_returned": 0,
            "malformed_records": [],
            "results": [],
        }


def _sdp_error_name(error_code):
    return {
        10013: "WSAEACCES",
        10014: "WSAEFAULT",
        10022: "WSAEINVAL",
        10091: "WSASYSNOTREADY",
        10102: "WSAENOMORE",
        10108: "WSASERVICE_NOT_FOUND",
        10110: "WSA_E_NO_MORE",
        10111: "WSA_E_CANCELLED",
    }.get(error_code, "unknown Winsock error")


def _sdp_status_from_error(error_code):
    if error_code == 10108:
        return "service_not_confirmed"
    if error_code in (10102, 10110):
        return "no_more_records"
    if error_code in (10013, 5):
        return "access_denied"
    return "query_failed"


def _looks_like_access_denied(message):
    lowered = message.casefold()
    return "access is denied" in lowered or "access to a cim resource was not available" in lowered or "wsaeacces" in lowered


def _inspect_windows_rfcomm_service_api(service_uuid):
    """Discover the target's RFCOMM SDP record using the Windows NS_BTH API."""
    if os.name != "nt":
        return {"status": "unsupported_platform", "api": "WSALookupServiceBeginW/NextW (NS_BTH)"}

    class Guid(ctypes.Structure):
        _fields_ = [
            ("Data1", ctypes.c_uint32),
            ("Data2", ctypes.c_uint16),
            ("Data3", ctypes.c_uint16),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    class SockaddrBth(ctypes.Structure):
        _pack_ = 1
        _fields_ = [
            ("address_family", ctypes.c_ushort),
            ("bluetooth_address", ctypes.c_ulonglong),
            ("service_class_id", Guid),
            ("port", ctypes.c_ulong),
        ]

    class WsaQuerySetW(ctypes.Structure):
        _fields_ = [
            ("size", ctypes.c_uint32),
            ("service_instance_name", ctypes.c_void_p),
            ("service_class_id", ctypes.c_void_p),
            ("version", ctypes.c_void_p),
            ("comment", ctypes.c_void_p),
            ("namespace", ctypes.c_uint32),
            ("namespace_provider_id", ctypes.c_void_p),
            ("context", ctypes.c_void_p),
            ("number_of_protocols", ctypes.c_uint32),
            ("protocols", ctypes.c_void_p),
            ("query_string", ctypes.c_void_p),
            ("number_of_cs_addrs", ctypes.c_uint32),
            ("csaddr_buffer", ctypes.c_void_p),
            ("output_flags", ctypes.c_uint32),
            ("blob", ctypes.c_void_p),
        ]

    class CsAddrInfo(ctypes.Structure):
        _fields_ = [
            ("local_address", ctypes.c_void_p),
            ("local_length", ctypes.c_int),
            ("remote_address", ctypes.c_void_p),
            ("remote_length", ctypes.c_int),
            ("socket_type", ctypes.c_int),
            ("protocol", ctypes.c_int),
        ]

    wsa = ctypes.WinDLL("ws2_32", use_last_error=True)
    wsa_startup = wsa.WSAStartup
    wsa_startup.argtypes = [ctypes.c_ushort, ctypes.c_void_p]
    wsa_startup.restype = ctypes.c_int
    wsa_cleanup = wsa.WSACleanup
    wsa_cleanup.restype = ctypes.c_int
    address_to_string = wsa.WSAAddressToStringW
    address_to_string.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    address_to_string.restype = ctypes.c_int
    lookup_begin = wsa.WSALookupServiceBeginW
    lookup_begin.argtypes = [ctypes.POINTER(WsaQuerySetW), ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)]
    lookup_begin.restype = ctypes.c_int
    lookup_next = wsa.WSALookupServiceNextW
    lookup_next.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(WsaQuerySetW)]
    lookup_next.restype = ctypes.c_int
    lookup_end = wsa.WSALookupServiceEnd
    lookup_end.argtypes = [ctypes.c_void_p]
    lookup_end.restype = ctypes.c_int
    get_last_error = wsa.WSAGetLastError
    get_last_error.restype = ctypes.c_int

    startup_data = ctypes.create_string_buffer(512)
    startup_result = wsa_startup(0x0202, ctypes.byref(startup_data))
    if startup_result:
        return {"status": "query_failed", "api": "WSAStartup", "error_code": startup_result, "error_name": _sdp_error_name(startup_result), "records_returned": 0, "endpoint_count": 0, "target_endpoints_returned": 0, "malformed_records": [], "results": []}

    lookup_handle = ctypes.c_void_p()
    try:
        address = SockaddrBth()
        address.address_family = 32  # AF_BTH
        address.bluetooth_address = int(RFCOMM_MAPPING_TARGET_MAC.replace(":", ""), 16)
        address.port = 0
        address_text = ctypes.create_unicode_buffer(40)
        address_text_length = ctypes.c_uint32(len(address_text))
        if address_to_string(
            ctypes.byref(address), ctypes.sizeof(address), None,
            address_text, ctypes.byref(address_text_length),
        ) != 0:
            error_code = get_last_error()
            return {"status": _sdp_status_from_error(error_code), "api": "WSAAddressToStringW", "error_code": error_code, "error_name": _sdp_error_name(error_code), "records_returned": 0, "endpoint_count": 0, "target_endpoints_returned": 0, "malformed_records": [], "results": []}
        address_input = {
            "bluetooth_address_hex": f"0x{address.bluetooth_address:012X}",
            "sockaddr_bth_size": ctypes.sizeof(SockaddrBth),
            "sockaddr_bth_bytes_hex": ctypes.string_at(ctypes.byref(address), ctypes.sizeof(address)).hex(" ").upper(),
            "wsa_address_string": address_text.value,
        }

        parsed_uuid = uuid.UUID(service_uuid.strip("{}"))
        service_guid = Guid(
            parsed_uuid.time_low,
            parsed_uuid.time_mid,
            parsed_uuid.time_hi_version,
            (ctypes.c_ubyte * 8).from_buffer_copy(parsed_uuid.bytes[8:]),
        )
        query = WsaQuerySetW()
        query.size = ctypes.sizeof(WsaQuerySetW)
        query.service_class_id = ctypes.cast(ctypes.pointer(service_guid), ctypes.c_void_p).value
        query.namespace = 16  # NS_BTH
        query.context = ctypes.cast(address_text, ctypes.c_void_p).value
        query.number_of_cs_addrs = 0
        return_flags = 0x0010 | 0x0100  # LUP_RETURN_NAME | LUP_RETURN_ADDR; used by NextW
        begin_flags = 0x2000 | 0x0020  # LUP_FLUSHCACHE | LUP_RETURN_TYPE; TYPE is BeginW-only
        if lookup_begin(ctypes.byref(query), begin_flags, ctypes.byref(lookup_handle)) != 0:
            error_code = get_last_error()
            return {
                "status": _sdp_status_from_error(error_code),
                "api": "WSALookupServiceBeginW/NextW (NS_BTH SDP)",
                "service_uuid": service_uuid,
                "bluetooth_address": RFCOMM_MAPPING_TARGET_MAC,
                "query_context": address_text.value,
                "address_input": address_input,
                "query_structure_size": ctypes.sizeof(WsaQuerySetW),
                "error_code": error_code,
                "error_name": _sdp_error_name(error_code),
                "records_returned": 0,
                "endpoint_count": 0,
                "target_endpoints_returned": 0,
                "malformed_records": [],
                "diagnostic_detail": (
                    "WSASERVICE_NOT_FOUND means Windows found no matching service in this query; Microsoft also documents it when no remote Bluetooth devices were found, so it does not alone prove the service is absent."
                    if error_code == 10108 else None
                ),
            }

        results = []
        malformed_records = []
        records_returned = 0
        endpoint_count = 0
        end_of_records_error = None
        while True:
            result_buffer = ctypes.create_string_buffer(65536)
            result_query = ctypes.cast(result_buffer, ctypes.POINTER(WsaQuerySetW)).contents
            result_query.size = ctypes.sizeof(WsaQuerySetW)
            buffer_length = ctypes.c_uint32(ctypes.sizeof(result_buffer))
            if lookup_next(lookup_handle, return_flags, ctypes.byref(buffer_length), ctypes.byref(result_query)) != 0:
                error_code = get_last_error()
                if error_code in (10102, 10110):  # WSAENOMORE / WSA_E_NO_MORE
                    end_of_records_error = error_code
                    break
                if error_code == 10014 and buffer_length.value > ctypes.sizeof(result_buffer):  # WSAEFAULT
                    result_buffer = ctypes.create_string_buffer(buffer_length.value)
                    result_query = ctypes.cast(result_buffer, ctypes.POINTER(WsaQuerySetW)).contents
                    result_query.size = ctypes.sizeof(WsaQuerySetW)
                    buffer_length = ctypes.c_uint32(ctypes.sizeof(result_buffer))
                    if lookup_next(lookup_handle, return_flags, ctypes.byref(buffer_length), ctypes.byref(result_query)) != 0:
                        error_code = get_last_error()
                        return {"status": _sdp_status_from_error(error_code), "api": "WSALookupServiceNextW", "error_code": error_code, "error_name": _sdp_error_name(error_code), "records_returned": records_returned, "endpoint_count": endpoint_count, "results": results, "malformed_records": malformed_records}
                else:
                    return {"status": _sdp_status_from_error(error_code), "api": "WSALookupServiceNextW", "error_code": error_code, "error_name": _sdp_error_name(error_code), "records_returned": records_returned, "endpoint_count": endpoint_count, "results": results, "malformed_records": malformed_records}

            records_returned += 1
            name = None
            if result_query.service_instance_name:
                name = ctypes.wstring_at(result_query.service_instance_name)
            if not result_query.csaddr_buffer or result_query.number_of_cs_addrs < 1:
                malformed_records.append({"service_name": name, "service_uuid": service_uuid, "issue": "Service record returned without CSADDR_INFO endpoint", "csaddr_count": result_query.number_of_cs_addrs})
                continue
            address_infos = ctypes.cast(
                result_query.csaddr_buffer, ctypes.POINTER(CsAddrInfo * result_query.number_of_cs_addrs)
            ).contents
            for address_info in address_infos:
                endpoint = address_info.local_address or address_info.remote_address
                if not endpoint:
                    malformed_records.append({"service_name": name, "service_uuid": service_uuid, "issue": "CSADDR_INFO contained no local or remote socket address"})
                    continue
                endpoint_count += 1
                sockaddr = ctypes.cast(endpoint, ctypes.POINTER(SockaddrBth)).contents
                bt_mac = ":".join(f"{sockaddr.bluetooth_address:012X}"[index:index + 2] for index in range(0, 12, 2))
                protocol = "RFCOMM" if sockaddr.address_family == 32 and 1 <= sockaddr.port <= 30 else None
                results.append({
                    "service_name": name,
                    "bluetooth_address": bt_mac,
                    "address_family": sockaddr.address_family,
                    "raw_endpoint": {
                        "address_family": sockaddr.address_family,
                        "bluetooth_address_hex": f"0x{sockaddr.bluetooth_address:012X}",
                        "service_class_id": str(uuid.UUID(fields=(sockaddr.service_class_id.Data1, sockaddr.service_class_id.Data2, sockaddr.service_class_id.Data3, sockaddr.service_class_id.Data4[0], sockaddr.service_class_id.Data4[1], int.from_bytes(bytes(sockaddr.service_class_id.Data4[2:]), "big")))),
                        "port": sockaddr.port,
                        "csaddr_socket_type": address_info.socket_type,
                        "csaddr_protocol": address_info.protocol,
                    },
                    "protocol": protocol or "unknown Bluetooth endpoint",
                    "rfcomm_channel": sockaddr.port if protocol == "RFCOMM" else None,
                    "service_uuid": service_uuid,
                    "evidence_source": "WSALookupServiceNextW LUP_RETURN_ADDR; CSADDR_INFO.LocalAddr; SOCKADDR_BTH.port",
                })

        target_results = [
            item for item in results
            if item.get("bluetooth_address", "").replace(":", "").casefold()
                == RFCOMM_MAPPING_TARGET_MAC.replace(":", "").casefold()
        ]
        has_rfcomm_endpoint = any(item.get("protocol") == "RFCOMM" and item.get("rfcomm_channel") for item in target_results)
        has_target_record = any(
            item.get("bluetooth_address", "").replace(":", "").casefold()
            == RFCOMM_MAPPING_TARGET_MAC.replace(":", "").casefold()
            for item in target_results
        ) or bool(malformed_records)
        status = (
            "service_found_with_rfcomm_channel" if has_rfcomm_endpoint else
            "service_found_without_rfcomm_endpoint" if has_target_record else
            "no_more_records" if records_returned == 0 else
            "address_mismatch"
        )
        return {
            "status": status,
            "api": "WSALookupServiceBeginW/NextW (NS_BTH SDP)",
            "service_uuid": service_uuid,
            "bluetooth_address": RFCOMM_MAPPING_TARGET_MAC,
            "address_input": address_input,
            "records_returned": records_returned,
            "endpoint_count": endpoint_count,
            "target_endpoints_returned": len(target_results),
            "results": target_results,
            "malformed_records": malformed_records,
            "end_of_records": end_of_records_error is not None,
            "end_of_records_error_code": end_of_records_error,
            "end_of_records_error_name": _sdp_error_name(end_of_records_error) if end_of_records_error is not None else None,
            "diagnostic_detail": (
                "Service query returned records, but none included a connectable RFCOMM endpoint."
                if target_results and not has_rfcomm_endpoint else
                "Enumeration completed without records; this is distinct from a BeginW WSASERVICE_NOT_FOUND error."
                if not target_results else None
            ),
            "error_code": None,
        }
    finally:
        if lookup_handle.value:
            lookup_end(lookup_handle)
        wsa_cleanup()


async def diagnose_moto_buds_gatt():
    """Resolve the PnP target to a scanned BLE device, then inspect GATT read-only."""
    target = re.sub(r"[^0-9A-Fa-f]", "", GATT_DIAGNOSTIC_TARGET_MAC).upper()
    try:
        pnp = enumerate_windows_bluetooth_devices()
    except Exception as error:
        return {
            "stage": "device_not_found",
            "target_mac": GATT_DIAGNOSTIC_TARGET_MAC,
            "error": f"Windows PnP lookup failed: {error}",
        }

    pnp_device = next(
        (device for device in pnp["devices"]
         if re.sub(r"[^0-9A-Fa-f]", "", device.get("mac") or "").upper() == target),
        None,
    )
    if pnp_device is None:
        return {
            "stage": "device_not_found",
            "target_mac": GATT_DIAGNOSTIC_TARGET_MAC,
            "error": "Target MAC is not present in the Windows Bluetooth PnP inventory.",
        }

    try:
        advertisements = await BleakScanner.discover(timeout=8.0, return_adv=True)
    except Exception as error:
        return {
            "stage": "ble_discovery_failed",
            "target_mac": GATT_DIAGNOSTIC_TARGET_MAC,
            "pnp_device": pnp_device,
            "error": str(error),
        }

    records = list(advertisements.values())
    address_matches = [
        (device, advertisement) for device, advertisement in records
        if re.sub(r"[^0-9A-Fa-f]", "", device.address).upper() == target
    ]
    match_method = "BLE address matched to PnP MAC"
    candidates = address_matches
    if not candidates:
        expected_name = (pnp_device.get("friendly_name") or "").strip().casefold()
        candidates = [
            (device, advertisement) for device, advertisement in records
            if expected_name and (device.name or advertisement.local_name or "").strip().casefold() == expected_name
        ]
        match_method = "unique exact BLE advertised name; BLE address may differ from classic PnP MAC"

    if len(candidates) != 1:
        reason = (
            "No matching BLE advertisement was found. Windows PnP identifies the Classic Bluetooth device; its BLE identity may differ or may not be advertising."
            if not candidates else
            "Multiple BLE advertisements have the target name; refusing to choose an ambiguous device."
        )
        return {
            "stage": "device_not_found",
            "target_mac": GATT_DIAGNOSTIC_TARGET_MAC,
            "pnp_device": pnp_device,
            "error": reason,
        }

    device, _advertisement = candidates[0]
    result = {
        "target_mac": GATT_DIAGNOSTIC_TARGET_MAC,
        "pnp_device": pnp_device,
        "ble_device": {"name": device.name, "address": device.address},
        "matched_by": match_method,
    }
    client = BleakClient(device, winrt={"use_cached_services": False})
    try:
        try:
            await client.connect()
        except Exception as error:
            return {**result, "stage": "gatt_connect_failed", "error": str(error)}

        try:
            services = []
            for service in client.services:
                services.append({
                    "uuid": service.uuid,
                    "characteristics": [
                        {"uuid": characteristic.uuid, "properties": list(characteristic.properties)}
                        for characteristic in service.characteristics
                    ],
                })
        except Exception as error:
            return {**result, "stage": "service_discovery_failed", "connected": True, "error": str(error)}
        return {**result, "stage": "service_discovery_successful", "connected": True, "services": services}
    finally:
        if client.is_connected:
            try:
                await client.disconnect()
            except Exception:
                pass


async def discover_ble_candidates():
    """Collect BLE advertisements and read-only PnP correlation evidence."""
    target_mac = re.sub(r"[^0-9A-Fa-f]", "", GATT_DIAGNOSTIC_TARGET_MAC).upper()
    try:
        pnp_devices = enumerate_windows_bluetooth_devices()["devices"]
        pnp_error = None
    except Exception as error:
        pnp_devices = []
        pnp_error = str(error)

    try:
        advertisements = await BleakScanner.discover(timeout=18.0, return_adv=True)
    except Exception as error:
        return {
            "status": "scan_failed",
            "error": str(error),
            "target": {"name": BLE_DISCOVERY_TARGET_NAME, "classic_mac": GATT_DIAGNOSTIC_TARGET_MAC},
            "windows_pnp_error": pnp_error,
            "devices_discovered": 0,
            "devices": [],
        }

    devices = []
    for device, advertisement in advertisements.values():
        name = device.name or ""
        local_name = advertisement.local_name or ""
        service_uuids = list(advertisement.service_uuids or [])
        service_data = {
            uuid: bytes(data).hex(" ").upper()
            for uuid, data in (advertisement.service_data or {}).items()
        }
        manufacturer_data = [
            {
                "company_id": company_id,
                "company_id_hex": f"0x{company_id:04X}",
                "data_hex": bytes(data).hex(" ").upper(),
            }
            for company_id, data in (advertisement.manufacturer_data or {}).items()
        ]
        normalized_address = re.sub(r"[^0-9A-Fa-f]", "", device.address).upper()
        matching_pnp = []
        for pnp in pnp_devices:
            pnp_mac = re.sub(r"[^0-9A-Fa-f]", "", pnp.get("mac") or "").upper()
            pnp_name = (pnp.get("friendly_name") or "").strip().casefold()
            if (pnp_mac and pnp_mac == normalized_address) or (
                pnp_name and pnp_name == (name or local_name).strip().casefold()
            ):
                matching_pnp.append({
                    "name": pnp.get("friendly_name"),
                    "status": pnp.get("status"),
                    "instance_id": pnp.get("instance_id"),
                    "hardware_ids": pnp.get("hardware_ids", []),
                    "match": "MAC and/or exact name",
                })

        searchable_name = f"{name} {local_name}".casefold()
        name_signals = [word for word in ("moto", "buds", "bass") if word in searchable_name]
        mac_matches = bool(normalized_address and normalized_address == target_mac)
        if mac_matches:
            reason = "BLE address equals the Classic PnP MAC; cross-transport identity still needs confirmation"
        elif name_signals:
            reason = "BLE name contains: " + ", ".join(name_signals) + "; candidate only, not identified"
        elif not name and not local_name and (service_uuids or service_data or manufacturer_data):
            reason = "Unnamed advertisement has service/manufacturer metadata; unconfirmed candidate"
        elif not name and not local_name:
            reason = "Unnamed BLE advertisement; no distinctive identity evidence"
        else:
            reason = "No Moto Buds name or Classic MAC match"

        devices.append({
            "address": device.address,
            "name": name,
            "local_name": local_name,
            "rssi": advertisement.rssi,
            "service_uuids": service_uuids,
            "service_data": service_data,
            "manufacturer_data": manufacturer_data,
            "name_signals": name_signals,
            "classic_mac_match": mac_matches,
            "candidate_reason": reason,
            "windows_pnp_matches": matching_pnp,
        })

    devices.sort(key=lambda item: (
        not (item["classic_mac_match"] or item["name_signals"]),
        not bool(item["manufacturer_data"] or item["service_data"] or item["service_uuids"]),
        item["name"].casefold(),
        item["address"],
    ))
    return {
        "status": "scan_successful",
        "target": {"name": BLE_DISCOVERY_TARGET_NAME, "classic_mac": GATT_DIAGNOSTIC_TARGET_MAC},
        "windows_pnp_error": pnp_error,
        "devices_discovered": len(devices),
        "classic_mac_seen": any(item["classic_mac_match"] for item in devices),
        "moto_buds_name_seen": any(item["name_signals"] for item in devices),
        "devices": devices,
    }


def run_on_ble_loop(coroutine):
    future = asyncio.run_coroutine_threadsafe(coroutine, loop)
    return future.result(timeout=45)


class RequestHandler(BaseHTTPRequestHandler):
    def log_message(self, _format, *_args):
        pass

    def send_json(self, payload, status=200):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", WEB_ORIGIN)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", WEB_ORIGIN)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        if self.path == "/api/control/state":
            try:
                self.send_json(read_control_state())
            except RfcommControlError as error:
                self.send_json({"error": str(error), "details": error.details}, 502)
            except Exception as error:
                self.send_json({"error": str(error)}, 500)
            return
        if self.path == "/api/windows-identity":
            try:
                self.send_json(inspect_windows_bluetooth_identity())
            except Exception as error:
                self.send_json({"error": str(error)}, 500)
            return
        if self.path == "/api/rfcomm-mapping":
            try:
                self.send_json(inspect_windows_rfcomm_mapping())
            except Exception as error:
                self.send_json({"error": str(error)}, 500)
            return
        if self.path == "/api/windows-devices":
            try:
                self.send_json(enumerate_windows_bluetooth_devices())
            except Exception as error:
                self.send_json({"error": str(error)}, 500)
            return
        if self.path != "/api/status":
            self.send_json({"error": "Not found"}, 404)
            return
        try:
            self.send_json(run_on_ble_loop(current_status()))
        except Exception as error:
            self.send_json({"error": str(error)}, 500)

    def do_POST(self):
        try:
            if self.path == "/api/control/noise":
                length = int(self.headers.get("Content-Length", "0"))
                request = json.loads(self.rfile.read(length) or b"{}")
                self.send_json(set_noise_mode(request.get("mode")))
                return
            if self.path == "/api/control/game-mode":
                length = int(self.headers.get("Content-Length", "0"))
                request = json.loads(self.rfile.read(length) or b"{}")
                self.send_json(set_game_mode(request.get("enabled")))
                return
            if self.path == "/api/control/hires":
                length = int(self.headers.get("Content-Length", "0"))
                request = json.loads(self.rfile.read(length) or b"{}")
                self.send_json(set_hires(request.get("enabled")))
                return
            if self.path == "/api/control/vol-boost":
                length = int(self.headers.get("Content-Length", "0"))
                request = json.loads(self.rfile.read(length) or b"{}")
                self.send_json(set_vol_boost(request.get("enabled")))
                return
            if self.path == "/api/control/spatial-audio":
                length = int(self.headers.get("Content-Length", "0"))
                request = json.loads(self.rfile.read(length) or b"{}")
                self.send_json(set_spatial_audio(request.get("enabled"), request.get("head_tracking", False)))
                return
            if self.path == "/api/control/spatial-settings":
                from windows_spatial import launch_windows_spatial_settings
                self.send_json(launch_windows_spatial_settings())
                return
            if self.path == "/api/control/eq":
                from rfcomm_control import set_custom_eq
                length = int(self.headers.get("Content-Length", "0"))
                request = json.loads(self.rfile.read(length) or b"{}")
                self.send_json(set_custom_eq(
                    request.get("bands", []),
                    request.get("preset_id", 0x3F)
                ))
                return
            if self.path == "/api/control/gesture":
                from rfcomm_control import set_gesture
                length = int(self.headers.get("Content-Length", "0"))
                request = json.loads(self.rfile.read(length) or b"{}")
                self.send_json(set_gesture(
                    int(request.get("earbud", 0)),
                    int(request.get("gesture_type", 1)),
                    int(request.get("function_id", 0))
                ))
                return
            if self.path == "/api/control/in-ear":
                from rfcomm_control import set_inear
                length = int(self.headers.get("Content-Length", "0"))
                request = json.loads(self.rfile.read(length) or b"{}")
                self.send_json(set_inear(bool(request.get("enabled", True))))
                return
            if self.path == "/api/control/dual-conn":
                from rfcomm_control import set_dual_connection
                length = int(self.headers.get("Content-Length", "0"))
                request = json.loads(self.rfile.read(length) or b"{}")
                self.send_json(set_dual_connection(bool(request.get("enabled", True))))
                return
            if self.path == "/api/control/fmd":
                from rfcomm_control import set_fmd
                length = int(self.headers.get("Content-Length", "0"))
                request = json.loads(self.rfile.read(length) or b"{}")
                self.send_json(set_fmd(int(request.get("left", 0)), int(request.get("right", 0))))
                return
            if self.path == "/api/control/fit":
                from rfcomm_control import set_fit_test
                length = int(self.headers.get("Content-Length", "0"))
                request = json.loads(self.rfile.read(length) or b"{}")
                self.send_json(set_fit_test(int(request.get("enabled", 0))))
                return

            if self.path == "/api/ble-discovery":
                self.send_json(run_on_ble_loop(discover_ble_candidates()))
                return
            if self.path == "/api/gatt-diagnostic":
                self.send_json(run_on_ble_loop(diagnose_moto_buds_gatt()))
                return
            if self.path == "/api/scan":
                self.send_json(run_on_ble_loop(scan_devices()))
                return
            if self.path == "/api/connect":
                length = int(self.headers.get("Content-Length", "0"))
                request = json.loads(self.rfile.read(length) or b"{}")
                result = run_on_ble_loop(connect_and_inspect(request.get("address", "")))
                self.send_json(result)
                return
            self.send_json({"error": "Not found"}, 404)
        except RfcommControlError as error:
            self.send_json({"error": str(error), "details": error.details}, 502)
        except ValueError as error:
            self.send_json({"error": str(error)}, 400)
        except Exception as error:
            self.send_json({"error": str(error)}, 500)


def main():
    global loop
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    server = ThreadingHTTPServer((HOST, PORT), RequestHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Windows BLE test bridge listening at http://{HOST}:{PORT}")
    print("Start the web UI with npm run dev; stop this bridge with Ctrl+C.")
    try:
        loop.run_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if connected_client is not None and connected_client.is_connected:
            loop.run_until_complete(connected_client.disconnect())
        server.shutdown()
        server.server_close()
        loop.close()


if __name__ == "__main__":
    main()
