# .NET managed UIA reader: powershell -File netuia_probe.ps1 HWND MARKER  -> one JSON line.
# System.Windows.Automation, control view (the client older inspectors such as UISpy use).
param([long]$Hwnd, [string]$Marker)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$sw = [System.Diagnostics.Stopwatch]::StartNew()
try {
    $root = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]$Hwnd)
} catch {
    Write-Output (@{ reader = "netuia"; ok = $false; why = "$_" } | ConvertTo-Json -Compress); exit
}
$walker = [System.Windows.Automation.TreeWalker]::ControlViewWalker
$count = 0; $found = $false; $docDesc = 0; $errors = 0
$stack = New-Object System.Collections.Stack
$stack.Push(@($root, $false))
while ($stack.Count -gt 0 -and $count -lt 20000) {
    $pair = $stack.Pop(); $el = $pair[0]; $inDoc = $pair[1]
    $count++
    if ($inDoc) { $docDesc++ }
    try {
        $name = $el.Current.Name
        $isDoc = $el.Current.ControlType -eq [System.Windows.Automation.ControlType]::Document
        if ($name -and $name.StartsWith($Marker)) { $found = $true }
        $c = $walker.GetFirstChild($el)
        while ($c -ne $null) { $stack.Push(@($c, ($inDoc -or $isDoc))); $c = $walker.GetNextSibling($c) }
    } catch { $errors++ }
}
$sw.Stop()
Write-Output (@{ reader = "netuia"; ok = $true; nodes = $count; walk_ms = [math]::Round($sw.Elapsed.TotalMilliseconds, 1);
                 web_doc_descendants = $docDesc; marker_found = $found; errors = $errors } | ConvertTo-Json -Compress)
