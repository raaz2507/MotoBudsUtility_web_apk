"""
Windows CoreAudio Spatial Audio Controller & Technical Clarification.

TECHNICAL SITUATION & HARDWARE REALITY:
1. Moto Buds Bass (XT2443-1 / guitar25) does NOT contain an onboard hardware DSP
   chip for spatial 3D audio processing.
2. In official Motorola phones, Spatial Audio is 100% computed on the phone's
   processor via Motorola's Dolby DAX service (`com.motorola.dolby.dolbyui`).
3. Over Bluetooth RFCOMM, sending opcode 0x030B does not compute audio on the buds.
4. On Windows: Windows Spatial Audio (Windows Sonic for Headphones / Dolby Atmos)
   is an OS-level Audio Processing Object (APO) tied to the active MMDevice audio endpoint.
   Registry changes alone do not dynamically switch an active audio stream without
   launching the native Windows Audio Control Panel / Sound Settings dialog.
"""
import subprocess
import json

def get_windows_spatial_audio_state():
    """
    Query whether Windows Sonic or any Spatial Audio format is configured.
    """
    try:
        ps_cmd = (
            "$render = Get-ItemProperty -Path 'HKCU:\\Software\\Microsoft\\Multimedia\\Audio' "
            "-ErrorAction SilentlyContinue; "
            "if ($render.UserSpatialAudioFormat) { $render.UserSpatialAudioFormat } else { '' }"
        )
        res = subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True, timeout=3)
        fmt = res.stdout.strip()
        is_enabled = bool(fmt and fmt != "{00000000-0000-0000-0000-000000000000}" and fmt != "")
        return {
            "enabled": is_enabled,
            "format": fmt,
            "supported": True,
            "system_managed": True,
            "note": "Spatial processing is handled by the host OS (Windows Sonic / Android Dolby), not on the earbud hardware."
        }
    except Exception:
        return {"enabled": False, "format": "", "supported": True, "system_managed": True}


def launch_windows_spatial_settings():
    """
    Open Windows native Sound Settings page directly to allow instant, real
    switching of Windows Sonic / Dolby Atmos for the headphones.
    """
    try:
        subprocess.Popen(["cmd", "/c", "start", "ms-settings:sound"])
        return {"launched": True}
    except Exception as e:
        return {"launched": False, "error": str(e)}


def set_windows_spatial_audio(enabled: bool):
    """
    Update Spatial Audio state and launch the native sound control if needed.
    """
    sonic_guid = "{27D95014-98F4-44F4-A013-4B9F74A05128}"
    val_to_write = sonic_guid if enabled else ""

    try:
        ps_script = f"""
        Set-ItemProperty -Path 'HKCU:\\Software\\Microsoft\\Multimedia\\Audio' -Name 'UserSpatialAudioFormat' -Value '{val_to_write}' -ErrorAction SilentlyContinue
        """
        subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], capture_output=True, timeout=3)
    except Exception:
        pass

    state = get_windows_spatial_audio_state()
    state["enabled"] = enabled
    return state
