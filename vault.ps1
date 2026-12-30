<#
    pico-vault helper (runs on the Windows host)

    Locks (encrypts) or unlocks (decrypts) ONE designated folder with AES-256.
    The key lives on the Pico drive (.enkripini), so the Pico is the physical key.

    Safety rails:
      - Only a dedicated folder named "PicoVault" (or one containing an
        empty ".pico-vault" marker) can be locked.
      - Refuses drive roots, Windows, Program Files, ProgramData and the
        bare user-profile folder.
      - Refuses junctions/symlinks inside the folder.
      - Refuses more than 5000 files or more than 2 GB.
      - Verifies every encrypted file by decrypting it again before the
        plaintext is deleted.

    Lab use only, on your own computer.
#>

param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('Lock', 'Unlock')]
    [string]$Mode,

    [Parameter(Mandatory = $true)]
    [string]$Target,

    [string]$Volume = 'DUCKY,CIRCUITPY',

    # Teks yang tampil di popup saat terkunci. Boleh diedit.
    [string]$PopupText = 'FOLDER INI TERKUNCI',

    # Path gambar untuk popup. Kosong = auto-cari popup.jpg/png/bmp di drive Pico.
    [string]$PopupImage = '',

    # Nama file penanda di dalam folder target. Bisa Anda ubah sendiri.
    [string]$Marker = '.pico-vault'
)

$ErrorActionPreference = 'Stop'

# Allow %USERPROFILE%, %PUBLIC%, %USERNAME%, etc. so the same payload can
# serve every Windows user. A plain path such as C:\Users\Public\PicoVault is
# left unchanged.
$Target = [System.Environment]::ExpandEnvironmentVariables($Target)
$PopupImage = [System.Environment]::ExpandEnvironmentVariables($PopupImage)

function Fail([string]$Message) {
    throw $Message
}

if ([string]::IsNullOrWhiteSpace($Marker) -or $Marker -in @('.', '..') -or $Marker -match '[\\/:*?"<>|]') {
    Fail ("Invalid marker name '{0}'. Use a plain file name without \ / : * ? < > |." -f $Marker)
}

function Find-Pico([string]$LabelsCsv) {
    $labels = @($LabelsCsv.Split(',') | ForEach-Object { $_.Trim() })
    $disk = Get-CimInstance -ClassName Win32_LogicalDisk |
            Where-Object { $labels -contains $_.VolumeName } |
            Select-Object -First 1
    if (-not $disk) {
        Fail ("Pico drive not found (volume labels: {0})." -f $LabelsCsv)
    }
    return $disk
}

function Get-Key([string]$PicoRoot, [bool]$Create) {
    $keyPath = Join-Path $PicoRoot '.enkripini'
    $legacyPath = Join-Path $PicoRoot 'vault.key'

    if (-not (Test-Path -LiteralPath $keyPath)) {
        # Backward-compat: pakai vault.key lama jika ada.
        if (Test-Path -LiteralPath $legacyPath) {
            $keyPath = $legacyPath
        }
        elseif (-not $Create) {
            Fail ".enkripini not found on the Pico drive. Lock (encrypt) first."
        }
        else {
            $bytes = New-Object byte[] 32
            $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
            $rng.GetBytes($bytes)
            $rng.Dispose()
            [System.IO.File]::WriteAllText($keyPath, [Convert]::ToBase64String($bytes))
            Write-Host ".enkripini created on the Pico drive. Keep the Pico safe."
        }
    }

    $b64 = [System.IO.File]::ReadAllText($keyPath).Trim()
    $key = [Convert]::FromBase64String($b64)
    if ($key.Length -ne 32) {
        Fail ".enkripini is not a 32-byte AES-256 key."
    }
    return ,$key
}

function Get-Aes([byte[]]$Key) {
    $aes = [System.Security.Cryptography.Aes]::Create()
    $aes.KeySize = 256
    $aes.Mode = [System.Security.Cryptography.CipherMode]::CBC
    $aes.Padding = [System.Security.Cryptography.PaddingMode]::PKCS7
    $aes.Key = $Key
    return $aes
}

function Get-Sha256Bytes([byte[]]$Data) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $hash = $sha.ComputeHash($Data)
    $sha.Dispose()
    return ,$hash
}

function Get-Sha256Hex([byte[]]$Data) {
    return [System.BitConverter]::ToString((Get-Sha256Bytes $Data))
}

function Unprotect-File([string]$EncPath, [byte[]]$Key) {
    $blob = [System.IO.File]::ReadAllBytes($EncPath)
    if ($blob.Length -lt 68) {
        Fail ("Bad vault file (too short): {0}" -f $EncPath)
    }

    $magic = [System.Text.Encoding]::ASCII.GetString($blob, 0, 4)
    if ($magic -ne 'PGV1') {
        Fail ("Not a pico-vault file: {0}" -f $EncPath)
    }

    $iv = New-Object byte[] 16
    [Array]::Copy($blob, 4, $iv, 0, 16)
    $storedHash = New-Object byte[] 32
    [Array]::Copy($blob, 20, $storedHash, 0, 32)
    $cipher = New-Object byte[] ($blob.Length - 52)
    [Array]::Copy($blob, 52, $cipher, 0, $cipher.Length)

    $aes = Get-Aes $Key
    $aes.IV = $iv
    $decryptor = $aes.CreateDecryptor()
    $inStream = New-Object System.IO.MemoryStream(,$cipher)
    $cs = New-Object System.Security.Cryptography.CryptoStream($inStream, $decryptor, [System.Security.Cryptography.CryptoStreamMode]::Read)
    $out = New-Object System.IO.MemoryStream
    $cs.CopyTo($out)
    $plain = $out.ToArray()

    $cs.Dispose()
    $out.Dispose()
    $inStream.Dispose()
    $decryptor.Dispose()
    $aes.Dispose()

    $actual = Get-Sha256Hex $plain
    $expected = [System.BitConverter]::ToString($storedHash)
    if ($actual -ne $expected) {
        Fail ("Wrong key or corrupted file: {0}" -f $EncPath)
    }

    return ,$plain
}

function Protect-File([string]$Path, [byte[]]$Key) {
    $plain = [System.IO.File]::ReadAllBytes($Path)

    $aes = Get-Aes $Key
    $aes.GenerateIV()
    $iv = $aes.IV
    $encryptor = $aes.CreateEncryptor()
    $ms = New-Object System.IO.MemoryStream
    $cs = New-Object System.Security.Cryptography.CryptoStream($ms, $encryptor, [System.Security.Cryptography.CryptoStreamMode]::Write)
    $cs.Write($plain, 0, $plain.Length)
    $cs.FlushFinalBlock()
    $cipher = $ms.ToArray()

    $cs.Dispose()
    $ms.Dispose()
    $encryptor.Dispose()
    $aes.Dispose()

    $rawHash = Get-Sha256Bytes $plain
    $magic = [System.Text.Encoding]::ASCII.GetBytes('PGV1')
    $out = New-Object System.IO.MemoryStream
    $out.Write($magic, 0, $magic.Length)
    $out.Write($iv, 0, $iv.Length)
    $out.Write($rawHash, 0, $rawHash.Length)
    $out.Write($cipher, 0, $cipher.Length)
    $blob = $out.ToArray()
    $out.Dispose()

    $encPath = $Path + '.enc'

    # Jangan pernah menimpa file .enc yang sudah ada. Ini bisa terjadi jika
    # proses LOCK sebelumnya terhenti setelah menulis .enc tetapi sebelum
    # menghapus plaintext. Kalau isinya sama, plaintext aman dihapus; kalau
    # berbeda/tidak bisa dibaca, berhenti tanpa menyentuh file apa pun.
    if (Test-Path -LiteralPath $encPath) {
        try {
            $existing = Unprotect-File $encPath $Key
        }
        catch {
            Fail ("Refusing to overwrite existing encrypted file: {0}" -f $encPath)
        }
        if ((Get-Sha256Hex $plain) -ne (Get-Sha256Hex $existing)) {
            Fail ("Refusing to overwrite existing encrypted file with different content: {0}" -f $encPath)
        }
        Remove-Item -LiteralPath $Path -Force
        return
    }

    [System.IO.File]::WriteAllBytes($encPath, [byte[]]$blob)

    # Verify the encrypted file before removing the only plaintext copy.
    $check = Unprotect-File $encPath $Key
    if ((Get-Sha256Hex $plain) -ne (Get-Sha256Hex $check)) {
        Remove-Item -LiteralPath $encPath -Force
        Fail ("Verification failed; original kept: {0}" -f $Path)
    }

    Remove-Item -LiteralPath $Path -Force
}

function Resolve-PopupImage([string]$ImagePath, [string]$PicoRoot) {
    if ($ImagePath) {
        # Jika user memberi nama file saja, cari di root Pico.
        if (-not [System.IO.Path]::IsPathRooted($ImagePath)) {
            $ImagePath = Join-Path $PicoRoot $ImagePath
        }
        if (Test-Path -LiteralPath $ImagePath -PathType Leaf) {
            return (Get-Item -LiteralPath $ImagePath).FullName
        }
    }
    foreach ($name in @('popup.jpg', 'popup.png', 'popup.jpeg', 'popup.bmp')) {
        $candidate = Join-Path $PicoRoot $name
        if (Test-Path -LiteralPath $candidate) {
            return (Get-Item -LiteralPath $candidate).FullName
        }
    }
    return $null
}

function Show-LockPopup([string]$Target, [string]$ImagePath, [string]$Message) {
    try {
        Add-Type -AssemblyName PresentationFramework -ErrorAction Stop
        Add-Type -AssemblyName PresentationCore -ErrorAction Stop
        Add-Type -AssemblyName WindowsBase -ErrorAction Stop
    }
    catch {
        Write-Host "Popup tidak bisa ditampilkan (WPF tidak tersedia): $_"
        Write-Host "Folder tetap terkunci. Jalankan UNLOCK untuk membuka."
        return $false
    }

    [xml]$xaml = @"
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        Title="Pico Vault"
        Height="620" Width="760"
        WindowStartupLocation="CenterScreen"
        Topmost="True"
        ResizeMode="CanMinimize"
        Background="#f3f3f3">
  <Grid Margin="16">
    <Grid.RowDefinitions>
      <RowDefinition Height="Auto"/>
      <RowDefinition Height="*"/>
      <RowDefinition Height="Auto"/>
      <RowDefinition Height="Auto"/>
    </Grid.RowDefinitions>

    <TextBlock Name="Msg" Grid.Row="0" TextWrapping="Wrap" FontSize="26" FontWeight="SemiBold"
               Foreground="#1a1a1a" TextAlignment="Center" Margin="0,0,0,12"/>

    <Border Grid.Row="1" Background="White" BorderBrush="#d0d0d0" BorderThickness="1" CornerRadius="4">
      <Grid>
        <Image Name="Img" Stretch="Uniform" Margin="10"/>
        <TextBlock Name="NoImg" Text="(Gambar tidak ditemukan)" HorizontalAlignment="Center"
                   VerticalAlignment="Center" Foreground="#888888" FontSize="16" Visibility="Collapsed"/>
      </Grid>
    </Border>

    <TextBlock Name="Status" Grid.Row="2" Text="Folder terkunci. Colok Pico (GP4 -&gt; GND) lalu boot untuk UNLOCK."
               TextAlignment="Center" Margin="0,12,0,0" Foreground="#444444" FontSize="14" TextWrapping="Wrap"/>

    <StackPanel Grid.Row="3" Orientation="Horizontal" HorizontalAlignment="Center" Margin="0,14,0,0">
      <Button Name="CheckBtn" Content="Cek Status Unlock" Width="170" Height="34" Margin="0,0,10,0"/>
      <Button Name="CloseBtn" Content="Tutup" Width="100" Height="34" IsEnabled="False"/>
    </StackPanel>
  </Grid>
</Window>
"@

    $reader = New-Object System.Xml.XmlNodeReader $xaml
    $window = [Windows.Markup.XamlReader]::Load($reader)
    $msg = $window.FindName('Msg')
    $img = $window.FindName('Img')
    $noImg = $window.FindName('NoImg')
    $status = $window.FindName('Status')
    $checkBtn = $window.FindName('CheckBtn')
    $closeBtn = $window.FindName('CloseBtn')
    $msg.Text = $Message

    $script:unlocked = $false

    $checkUnlock = {
        $remaining = @(Get-ChildItem -LiteralPath $Target -Recurse -File -Filter '*.enc' -Force -ErrorAction SilentlyContinue |
            Where-Object { -not ($_.Attributes -band [System.IO.FileAttributes]::ReparsePoint) })
        if ($remaining.Count -eq 0) {
            $script:unlocked = $true
            $status.Text = "Folder sudah di-UNLOCK. Jendela bisa ditutup."
            $status.Foreground = [System.Windows.Media.Brushes]::ForestGreen
            $closeBtn.IsEnabled = $true
            return $true
        }
        $status.Text = "Masih terkunci ($($remaining.Count) file .enc). Colok Pico (GP4 -> GND) lalu boot untuk UNLOCK."
        $status.Foreground = [System.Windows.Media.Brushes]::DarkRed
        return $false
    }

    $loadedImage = $false
    if ($ImagePath -and (Test-Path -LiteralPath $ImagePath -PathType Leaf)) {
        try {
            $bmp = New-Object System.Windows.Media.Imaging.BitmapImage
            $bmp.BeginInit()
            $bmp.UriSource = New-Object System.Uri((Get-Item -LiteralPath $ImagePath).FullName, [System.UriKind]::Absolute)
            $bmp.CacheOption = [System.Windows.Media.Imaging.BitmapCacheOption]::OnLoad
            $bmp.EndInit()
            $bmp.Freeze()
            $img.Source = $bmp
            $loadedImage = $true
        }
        catch {
            Write-Host "Gagal memuat gambar popup: $_"
        }
    }
    if (-not $loadedImage) {
        $noImg.Visibility = [System.Windows.Visibility]::Visible
    }

    $checkBtn.Add_Click({
        $ok = & $checkUnlock
        if ($ok) {
            $timer.Stop()
            $window.Close()
        }
    })

    $closeBtn.Add_Click({
        if ($script:unlocked) {
            $window.Close()
        }
    })

    $window.Add_Closing({
        param($sender, $e)
        if (-not $script:unlocked) {
            # Tidak bisa ditutup selama masih terkunci.
            $e.Cancel = $true
            & $checkUnlock | Out-Null
        }
    })

    # Poll for unlock: when no .enc files remain, allow/auto-close.
    $timer = New-Object System.Windows.Threading.DispatcherTimer
    $timer.Interval = [TimeSpan]::FromSeconds(2)
    $timer.Add_Tick({
        $ok = & $checkUnlock
        if ($ok) {
            $timer.Stop()
            $window.Close()
        }
    })
    $timer.Start()

    $window.ShowDialog() | Out-Null
    return $true
}

# --- locate the Pico drive ------------------------------------------------
$disk = Find-Pico $Volume
$picoRoot = $disk.DeviceID + '\'
$popupImagePath = Resolve-PopupImage $PopupImage $picoRoot

# --- validate the target folder ------------------------------------------
if (-not (Test-Path -LiteralPath $Target)) {
    if ($Mode -eq 'Lock' -and $Target.TrimEnd('\') -match '(?i)\\PicoVault$') {
        # Convenience for %USERPROFILE%\PicoVault / %PUBLIC%\PicoVault:
        # create an empty, clearly named vault folder on first use.
        New-Item -ItemType Directory -Path $Target -Force | Out-Null
        Write-Host "Created vault folder: $Target"
    }
    else {
        Fail ("Target folder not found: {0}" -f $Target)
    }
}

$targetItem = Get-Item -LiteralPath $Target -ErrorAction Stop
if (-not $targetItem.PSIsContainer) {
    Fail ("Target is not a folder: {0}" -f $Target)
}

$targetFull = $targetItem.FullName.TrimEnd('\')
$targetLower = $targetFull.ToLowerInvariant()
$driveRoot = [System.IO.Path]::GetPathRoot($targetFull).TrimEnd('\')
$systemRoot = ($env:SystemRoot).TrimEnd('\')
$programFiles = ($env:ProgramFiles).TrimEnd('\')
$programData = ($env:ProgramData).TrimEnd('\')
$userProfile = ($env:USERPROFILE).TrimEnd('\')

# Folder sistem ditolak beserta seluruh subfoldernya. Folder profil user
# hanya ditolak jika persis root profil, supaya subfolder seperti
# Downloads\raspi_test tetap boleh.
$blockedExact = @($userProfile)
$blockedPrefixes = @($systemRoot, $programFiles, $programData)
if (${env:ProgramFiles(x86)}) {
    $blockedPrefixes += ${env:ProgramFiles(x86)}.TrimEnd('\')
}

if ($targetFull -eq $driveRoot) {
    Fail "Safety stop: refusing to use a drive root as the vault."
}
if ($blockedExact -contains $targetFull) {
    Fail ("Safety stop: refusing to use {0} as the vault." -f $targetFull)
}
foreach ($prefix in $blockedPrefixes) {
    if (-not $prefix) { continue }
    $blockedPath = $prefix.TrimEnd('\').ToLowerInvariant()
    if ($targetLower -eq $blockedPath -or $targetLower.StartsWith($blockedPath + '\')) {
        Fail ("Safety stop: refusing to use {0} as the vault." -f $targetFull)
    }
}
if ($targetItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
    Fail "Safety stop: target folder is a junction/symlink."
}

# Marker guard: only a dedicated, marked folder may be encrypted.
$marker = Join-Path $targetFull $Marker
if (-not (Test-Path -LiteralPath $marker)) {
    if ($targetItem.Name -ieq 'PicoVault') {
        [System.IO.File]::WriteAllText($marker, '')
        Write-Host "Created marker: $marker"
    }
    else {
        Fail ("Safety stop: {0} is not marked as a vault. Rename it to 'PicoVault' or create an empty file named '{1}' in it." -f $targetFull, $Marker)
    }
}

# Refuse junctions/symlinks so we cannot escape the vault folder.
$reparseDirs = @(Get-ChildItem -LiteralPath $targetFull -Recurse -Directory -Force -ErrorAction SilentlyContinue |
    Where-Object { $_.Attributes -band [System.IO.FileAttributes]::ReparsePoint })
if ($reparseDirs.Count -gt 0) {
    Fail "Safety stop: the vault contains a junction/symlink. Remove it first."
}

$skipNames = @($Marker, '.enkripini', 'vault.key', 'vault_log.txt', 'vault_manifest.json')

if ($Mode -eq 'Lock') {
    $files = @(Get-ChildItem -LiteralPath $targetFull -Recurse -File -Force -ErrorAction Stop |
        Where-Object {
            ($skipNames -notcontains $_.Name) -and
            (-not $_.Name.ToLower().EndsWith('.enc')) -and
            (-not ($_.Attributes -band [System.IO.FileAttributes]::ReparsePoint))
        })

    $key = Get-Key $picoRoot $true
    $done = 0
    if ($files.Count -eq 0) {
        Write-Host "Nothing to lock (no plaintext files found)."
    }
    else {
        if ($files.Count -gt 5000) {
            Fail ("Safety stop: {0} files found; the limit is 5000." -f $files.Count)
        }

        $totalBytes = ($files | Measure-Object -Property Length -Sum).Sum
        if ($totalBytes -gt 2GB) {
            Fail ("Safety stop: {0:N0} bytes is over the 2 GB limit." -f $totalBytes)
        }

        Write-Host ("Locking {0} file(s) in {1}" -f $files.Count, $targetFull)
        foreach ($file in $files) {
            if (-not (Test-Path -LiteralPath $file.FullName)) { continue }
            Protect-File $file.FullName $key
            $done++
            Write-Host ("  locked: {0}" -f $file.FullName)
        }

        Add-Content -LiteralPath (Join-Path $picoRoot 'vault_log.txt') -Value (
            "{0} LOCK {1} files={2}" -f (Get-Date -Format 's'), $targetFull, $done)
        Write-Host ("Done. Locked {0} file(s). Keep the Pico safe: it holds the key." -f $done)
    }

    # Tampilkan popup jika folder sedang terkunci (ada .enc) atau baru saja dikunci.
    # Loop: jika popup tertutup tapi masih terkunci, popup akan muncul lagi.
    while ($true) {
        $encRemaining = @(Get-ChildItem -LiteralPath $targetFull -Recurse -File -Filter '*.enc' -Force -ErrorAction SilentlyContinue |
            Where-Object { -not ($_.Attributes -band [System.IO.FileAttributes]::ReparsePoint) })
        if ($encRemaining.Count -eq 0) { break }
        Write-Host "Menampilkan popup terkunci (tidak bisa ditutup sebelum UNLOCK)..."
        if (-not (Show-LockPopup -Target $targetFull -ImagePath $popupImagePath -Message $PopupText)) {
            # WPF tidak tersedia: jangan berputar selamanya di background.
            Write-Host "Popup tidak tersedia; folder tetap terkunci. Jalankan UNLOCK."
            break
        }
        Start-Sleep -Milliseconds 500
    }
}
else {
    $encFiles = @(Get-ChildItem -LiteralPath $targetFull -Recurse -File -Filter '*.enc' -Force -ErrorAction Stop |
        Where-Object { -not ($_.Attributes -band [System.IO.FileAttributes]::ReparsePoint) })
    if ($encFiles.Count -eq 0) {
        Write-Host "Nothing to unlock (no .enc files found)."
        exit 0
    }

    $key = Get-Key $picoRoot $false
    Write-Host ("Unlocking {0} file(s) in {1}" -f $encFiles.Count, $targetFull)
    $done = 0
    foreach ($enc in $encFiles) {
        $dest = $enc.FullName.Substring(0, $enc.FullName.Length - 4)
        if (Test-Path -LiteralPath $dest) {
            Fail ("Refusing to overwrite existing file: {0}" -f $dest)
        }

        $plain = Unprotect-File $enc.FullName $key
        [System.IO.File]::WriteAllBytes($dest, [byte[]]$plain)
        Remove-Item -LiteralPath $enc.FullName -Force
        $done++
        Write-Host ("  unlocked: {0}" -f $dest)
    }

    Add-Content -LiteralPath (Join-Path $picoRoot 'vault_log.txt') -Value (
        "{0} UNLOCK {1} files={2}" -f (Get-Date -Format 's'), $targetFull, $done)
    Write-Host ("Done. Unlocked {0} file(s)." -f $done)
}
