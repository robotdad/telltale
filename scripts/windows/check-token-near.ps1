param([Parameter(Mandatory=$true)][string]$InputPath,[Parameter(Mandatory=$true)][string]$OutputPath)
$ErrorActionPreference='Stop'
Add-Type -Path (Join-Path $PSScriptRoot '../../prose_detector/review/TokenNearMatch.cs')
$encoding=[System.Text.UTF8Encoding]::new($false)
$writer=[System.IO.StreamWriter]::new($OutputPath,$false,$encoding)
try {
  foreach($line in [System.IO.File]::ReadLines($InputPath,$encoding)) {
    if(-not $line.Trim()){continue}
    $job=ConvertFrom-Json $line
    if ($job.mode -eq 'whole') {
      $value=@{id=$job.id;distance=[TokenNearMatch]::WholeDistance([int[]]$job.reference,[int[]]$job.output)}
    } else {
      $hit=[TokenNearMatch]::Find([int[]]$job.reference,[int[]]$job.output)
      $value=@{id=$job.id;witness=$hit}
    }
    $writer.WriteLine((ConvertTo-Json -Depth 10 -Compress $value))
    $writer.Flush()
  }
} finally {$writer.Dispose()}
