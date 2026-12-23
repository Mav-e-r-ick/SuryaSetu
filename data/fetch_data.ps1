# Windows version of data/fetch_data.sh: downloads the public data used by SuryaSetu into data\external\
# (not committed). Each repository is pinned to the exact commit the results were produced with.
# Sources and caveats: data\DATA_SOURCES.md. About 300-400 MB in total.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$dest = Join-Path $PSScriptRoot "external"
New-Item -ItemType Directory -Force -Path $dest | Out-Null
$repos = @(
  @("MYTH-09/IEMS_CC", "MYTH-09_IEMS_CC", "a78a0ecdc9009db9602107aa9cbe89b60ba20a77"),
  @("divyeshBhartiya/IEXInsiderMCP", "iexinsider", "d1ffd7373f9044d53d475d41d8cdbe7c2ee3abc2"),
  @("rohaniyer27/iex-dam-market-analysis", "rohaniyer27_iex-dam-market-analysis", "0e0ef9f7026efdcc89ce5abfc2451c6ea8bb1960"),
  @("krish-exe/Indian-Energy-Generation-Observatory", "krish-exe_Indian-Energy-Generation-Observatory", "04173582d3e9d49af4df79cd7b7839390416aaaf")
)
foreach ($r in $repos) {
  $repo, $dir, $commit = $r
  $target = Join-Path $dest $dir
  if (Test-Path (Join-Path $target ".fetched")) { Write-Host "$dir already present"; continue }
  if (Test-Path $target) { Remove-Item -Recurse -Force $target }
  $zip = Join-Path $env:TEMP "$dir.zip"
  $tmp = Join-Path $env:TEMP "$dir-unzip"
  Write-Host "Downloading $repo at $($commit.Substring(0,7)) ..."
  for ($i = 1; $i -le 3; $i++) {
    try { Invoke-WebRequest -Uri "https://codeload.github.com/$repo/zip/$commit" -OutFile $zip -TimeoutSec 600; break }
    catch { if ($i -eq 3) { throw } ; Write-Host "  retrying ($i)..."; Start-Sleep -Seconds 5 }
  }
  if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
  Expand-Archive -Path $zip -DestinationPath $tmp -Force
  $inner = Get-ChildItem $tmp -Directory | Select-Object -First 1
  Move-Item $inner.FullName $target
  Set-Content -Path (Join-Path $target ".fetched") -Value $commit
  Remove-Item -Recurse -Force $tmp, $zip
  Write-Host "  $dir ready"
}
Write-Host "Data ready in $dest"
