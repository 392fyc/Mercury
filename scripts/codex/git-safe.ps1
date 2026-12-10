# Forwarder: the controlled Git entry lives in the git-safe pack (Issue #723); this path stays for existing references.
[CmdletBinding()]
param(
  [Parameter(Mandatory = $true, Position = 0)]
  [ValidateSet("add", "commit", "push", "sync", "pull", "merge", "abort-sync", "fast-forward", "retire-worktree")]
  [string]$Action,

  # The alias keeps the short form -m unambiguous now that -MessageFile also starts with -m.
  [Alias("m")]
  [string]$Message,

  [string]$MessageFile,

  [string]$WorktreePath,

  [Parameter(ValueFromRemainingArguments = $true)]
  [string[]]$Arguments
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
& (Join-Path $PSScriptRoot "..\..\packs\git-safe\scripts\git-safe.ps1") @PSBoundParameters
exit $LASTEXITCODE
