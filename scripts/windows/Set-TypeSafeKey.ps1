$ErrorActionPreference = 'Stop'
$secret = Read-Host 'Paste your TypeSafe API key (hidden)' -AsSecureString
$pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
try {
    $keyValue = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer).Trim()
    if ([string]::IsNullOrWhiteSpace($keyValue)) { throw 'The key was empty; nothing saved.' }
    [Environment]::SetEnvironmentVariable('TYPESAFE_API_KEY', $keyValue, 'User')
    $env:TYPESAFE_API_KEY = $keyValue
    Write-Host 'Saved TYPESAFE_API_KEY in your Windows user environment and this PowerShell session. The key was not written to the repository.'
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
    $keyValue = $null
    $secret.Dispose()
}
