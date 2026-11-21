# Q6: which of the given test tokens are in Win+V clipboard history. Prints one JSON line.
# Only the tokens are searched for; nothing else from the history is printed or kept.
# Run with Windows PowerShell 5.1 (powershell.exe), which can call WinRT directly.
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, $type) { $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op)); $t.Wait(-1) | Out-Null; $t.Result }
[Windows.ApplicationModel.DataTransfer.Clipboard, Windows.ApplicationModel.DataTransfer, ContentType = WindowsRuntime] | Out-Null
$found = @{}
foreach ($tok in $args) { $found[$tok] = $false }
try {
  $r = Await ([Windows.ApplicationModel.DataTransfer.Clipboard]::GetHistoryItemsAsync()) ([Windows.ApplicationModel.DataTransfer.ClipboardHistoryItemsResult])
  foreach ($it in $r.Items) {
    if ($it.Content.Contains('Text')) {
      $txt = Await ($it.Content.GetTextAsync()) ([string])
      foreach ($tok in $args) { if ($txt -like "*$tok*") { $found[$tok] = $true } }
    }
  }
  @{ status = "$($r.Status)"; count = $r.Items.Count; found = $found } | ConvertTo-Json -Compress
} catch {
  @{ error = "$($_.Exception.Message)" } | ConvertTo-Json -Compress
}
