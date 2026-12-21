using namespace System.Windows.Automation
[CmdletBinding()]
param(
    [ValidateSet('Windows','Show','Tree','Expand','Collapse','Invoke','SetValue','Select','Toggle')]
    [string]$Action = 'Windows',
    [int]$Handle,
    [string]$Id,
    [string]$Name,
    [string]$Type,
    [string]$Key,
    [string]$Value
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient
$processes = @(Get-Process -Name 'Pegete.SMI' -ErrorAction SilentlyContinue)
if (!$processes.Count) { throw 'SMI is not running.' }
if ($Action -eq 'Windows') {
    foreach ($process in $processes) {
        $owns = [PropertyCondition]::new([AutomationElement]::ProcessIdProperty, $process.Id)
        $windows = [AutomationElement]::RootElement.FindAll([TreeScope]::Children, $owns)
        foreach ($window in $windows) {
            $wp = $null
            $visual = if ($window.TryGetCurrentPattern([WindowPattern]::Pattern,[ref]$wp)) {$wp.Current.WindowVisualState}
            [pscustomobject]@{Handle=$window.Current.NativeWindowHandle; Title=$window.Current.Name; Visual=$visual; Process=$process.Id; Path=$process.Path}
        }
    }
    return
}
if (!$Handle) { throw 'Choose a current top-level Handle from Windows.' }
$root = [AutomationElement]::FromHandle([IntPtr]$Handle)
if ($root.Current.ProcessId -notin $processes.Id) { throw 'Window is outside SMI.' }
$windowPattern = $null
$hasWindowPattern = $root.TryGetCurrentPattern([WindowPattern]::Pattern,[ref]$windowPattern)
if ($Action -eq 'Show') {
    if (!$hasWindowPattern) {throw 'Window cannot be restored using WindowPattern.'}
    if ($windowPattern.Current.WindowVisualState -eq [WindowVisualState]::Minimized) {
        $windowPattern.SetWindowVisualState([WindowVisualState]::Normal)
    }
    return
}
if ($Action -ne 'Tree' -and $hasWindowPattern -and $windowPattern.Current.WindowVisualState -eq [WindowVisualState]::Minimized) {
    throw 'SMI is minimized. Show the target window before acting.'
}
$elements = $root.FindAll([TreeScope]::Descendants,[Condition]::TrueCondition)
$seen = [System.Collections.Generic.HashSet[string]]::new()
$targets = @(foreach ($element in $elements) {
    $c = $element.Current
    if ($c.ProcessId -ne $root.Current.ProcessId) {continue}
    if ($Id -and $c.AutomationId -cne $Id) {continue}
    if ($Name -and $c.Name -cne $Name) {continue}
    if ($Type -and $c.ControlType.ProgrammaticName -ne "ControlType.$Type") {continue}
    $runtimeKey = $element.GetRuntimeId() -join '.'
    if ($Key -and $runtimeKey -ne $Key) {continue}
    if (!$seen.Add($runtimeKey)) {continue}
    $element
})
if ($Action -eq 'Tree') {
    foreach ($element in $targets) {
        $c = $element.Current
        $valueProvider = $null
        $valueText = if (!$c.IsPassword -and $element.TryGetCurrentPattern([ValuePattern]::Pattern,[ref]$valueProvider)) {$valueProvider.Current.Value}
        $stateProvider = $null
        $state = if ($element.TryGetCurrentPattern([TogglePattern]::Pattern,[ref]$stateProvider)) {
            $stateProvider.Current.ToggleState.ToString()
        } elseif ($element.TryGetCurrentPattern([SelectionItemPattern]::Pattern,[ref]$stateProvider)) {
            $stateProvider.Current.IsSelected
        } elseif ($element.TryGetCurrentPattern([ExpandCollapsePattern]::Pattern,[ref]$stateProvider)) {
            $stateProvider.Current.ExpandCollapseState.ToString()
        }
        $patterns = $element.GetSupportedPatterns() | ForEach-Object {$_.ProgrammaticName.Split('.')[0].Replace('PatternIdentifiers','')}
        [pscustomobject]@{Key=$element.GetRuntimeId() -join '.'; Type=$c.ControlType.ProgrammaticName.Split('.')[-1]; Name=$c.Name; Id=$c.AutomationId; Enabled=$c.IsEnabled; Offscreen=$c.IsOffscreen; Value=$valueText; State=$state; Patterns=$patterns -join ','}
    }
    return
}
if (!($Id -or $Key -or $Name) -or $targets.Count -ne 1) {throw "Require exactly one observed target. Matches: $($targets.Count)"}
$target = $targets[0]
if (!$root.Current.IsEnabled -or !$target.Current.IsEnabled -or $target.Current.IsOffscreen) { throw 'Window or control unavailable. Inspect windows and modal dialogs.' }
switch ($Action) {
    'Expand'   {
        $menu = $target.GetCurrentPattern([ExpandCollapsePattern]::Pattern)
        $menu.Expand()
        if ($menu.Current.ExpandCollapseState -eq [ExpandCollapseState]::Collapsed) {throw 'Menu remained collapsed. Check foreground and modal windows.'}
    }
    'Collapse' {
        $menu = $target.GetCurrentPattern([ExpandCollapsePattern]::Pattern)
        $menu.Collapse()
        if ($menu.Current.ExpandCollapseState -ne [ExpandCollapseState]::Collapsed) {throw 'Menu did not collapse. Inspect it.'}
    }
    'Invoke'   { $target.GetCurrentPattern([InvokePattern]::Pattern).Invoke() }
    'Select'   { $target.GetCurrentPattern([SelectionItemPattern]::Pattern).Select() }
    'Toggle'   { $target.GetCurrentPattern([TogglePattern]::Pattern).Toggle() }
    'SetValue' {
        if (!$PSBoundParameters.ContainsKey('Value')) {throw 'Supply -Value explicitly.'}
        $provider = $target.GetCurrentPattern([ValuePattern]::Pattern)
        $provider.SetValue($Value)
        if ($provider.Current.Value -cne $Value) {throw 'Value readback differs. Inspect the form.'}
    }
}
Write-Output "$Action delivered. Inspect the resulting window state."
