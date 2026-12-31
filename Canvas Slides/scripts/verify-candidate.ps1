param(
 [Parameter(Mandatory)][string]$Baseline,
 [Parameter(Mandatory)][string]$PythonExe,
 [string]$RunName = ('check-' + (Get-Date -Format 'yyyyMMdd-HHmmss')),
 [string[]]$Only = @()
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$Baseline = (Resolve-Path -LiteralPath $Baseline).Path
$PythonExe = (Resolve-Path -LiteralPath $PythonExe).Path
if ((Get-Content -LiteralPath (Join-Path $Baseline 'dist\manifest.json') -Raw | ConvertFrom-Json).version -ne '0.3.1') {
 throw 'A built Canvas Slides v0.3.1 baseline is required.'
}
if ($RunName -notmatch '^[a-zA-Z0-9_-]+$') {throw 'Invalid run name'}
$dir = Join-Path $PWD ('output\' + $RunName)
if(Test-Path -LiteralPath $dir){throw 'Choose a fresh run name.'}
[void](New-Item -ItemType Directory -Path $dir)
$jobs = [ordered]@{
 unit = @('npm.cmd','test')
 build = @('npm.cmd','run','build')
 fixtures = @('node','scripts/generate-fixtures.mjs')
 model = @($PythonExe,'scripts/verify_invariants.py')
 counters = @('node','--expose-gc','scripts/counterexamples.mjs',$Baseline)
 size = @('node','scripts/measure.mjs',$Baseline)
 navigation = @($PythonExe,'scripts/navigation_acceptance.py')
 pointer = @($PythonExe,'scripts/first_click.py',"$RunName-pointer")
 images = @($PythonExe,'scripts/image_limits.py',"$RunName-images")
 geometry = @($PythonExe,'scripts/geometry_properties.py','dist',"$RunName-geometry")
 styles = @($PythonExe,'scripts/styles_acceptance.py',$Baseline,"$RunName-styles")
 native = @($PythonExe,'scripts/acceptance.py')
 dom = @($PythonExe,'scripts/acceptance.py','--dom')
 advanced = @($PythonExe,'scripts/advanced_acceptance.py')
 layouts = @($PythonExe,'scripts/layouts_acceptance.py')
 playback = @($PythonExe,'scripts/playback_acceptance.py')
 fidelity = @($PythonExe,'scripts/fidelity_acceptance.py')
 example = @($PythonExe,'examples/vitamin-c-style-a/verify.py')
 workbench = @($PythonExe,'scripts/workbench_acceptance.py')
 appearance = @($PythonExe,'scripts/appearance_acceptance.py')
 upgrade = @($PythonExe,'scripts/upgrade_acceptance.py','--baseline',(Join-Path $Baseline 'dist'),'--candidate','dist')
}
$env:PYTHONIOENCODING='utf-8'
$env:NO_COLOR='1'
$env:PYTHONUTF8='1'
$results = [ordered]@{}
foreach($name in $Only){if(!$jobs.Contains($name)){throw "Unknown check $name"}}
foreach($key in $jobs.Keys){
 if($Only.Count -and $key -notin $Only){continue}
 $command = $jobs[$key][0]
 $parameters = $jobs[$key][1..($jobs[$key].Count-1)]
 $log = Join-Path $dir "$key.log"
 $start = Get-Date
 & $command @parameters *> $log
 $code=$LASTEXITCODE
 $results[$key] = @{code=$code; seconds=[Math]::Round(((Get-Date)-$start).TotalSeconds,2)}
 $results | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $dir 'results.json') -Encoding utf8
 Write-Output "$key $code"
 if($code){
  Get-Content -LiteralPath $log -Tail 16
  if($key -in 'build','fixtures'){exit $code}
 }
}
if($results.Values | Where-Object {$_.code -ne 0}){exit 1}
exit 0
