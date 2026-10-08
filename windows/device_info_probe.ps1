$devices = Get-PnpDevice -Class Bluetooth
foreach ($d in $devices) {
    if ($d.FriendlyName -like "*moto*" -or $d.InstanceId -like "*54845069BB9D*") {
        Write-Host "Found device:" $d.FriendlyName $d.InstanceId
        $props = Get-PnpDeviceProperty -InstanceId $d.InstanceId
        foreach ($p in $props) {
            if ($p.KeyName -match "Name" -or $p.KeyName -match "Battery" -or $p.KeyName -match "Level") {
                Write-Host "  $($p.KeyName) = $($p.Data)"
            }
        }
    }
}
