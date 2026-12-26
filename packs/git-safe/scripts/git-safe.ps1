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

foreach ($inherited in @("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")) {
  # An inherited override would point every git call below at another repository than the one holding this script.
  if ([Environment]::GetEnvironmentVariable($inherited)) {
    throw "Unset the inherited $inherited before using this script."
  }
}
function Invoke-Utf8Native {
  # git and gh write UTF-8, but PowerShell decodes an external command's output with the console code page. Under GBK
  # that garbles non-ASCII text such as Chinese paths and check names, and can swallow a closing quote so JSON stops
  # parsing. Read the output as UTF-8 and put the console back. Without a console the assignment can throw; then keep
  # the old behaviour rather than fail.
  param([string]$Command, [string[]]$NativeArgs, [switch]$WithStderr)

  $previousEncoding = [Console]::OutputEncoding
  $switched = $false
  try {
    [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $switched = $true
  } catch {
    $switched = $false
  }
  try {
    if ($WithStderr) {
      # Windows PowerShell 5.1 turns each stderr line merged by 2>&1 into an error record, which "Stop" would throw
      # on; keep going here and let the caller read $LASTEXITCODE.
      $ErrorActionPreference = "Continue"
      & $Command @NativeArgs 2>&1 | ForEach-Object { "$_" }
    } else {
      & $Command @NativeArgs 2>$null
    }
  } finally {
    if ($switched) { [Console]::OutputEncoding = $previousEncoding }
  }
}

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
# The repository is the Git work tree that holds this script, never the caller's current directory: an agent in
# another checkout that calls this copy acts on this copy's work tree (installed under .mercury/packs/git-safe/scripts/
# or, in Mercury itself, under packs/git-safe/scripts/). Issue #723.
$repoRoot = Invoke-Utf8Native "git" @("-C", $scriptDir, "rev-parse", "--show-toplevel")
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace("$repoRoot")) {
  throw "This script must live inside the Git work tree it guards."
}
$repoRoot = (Resolve-Path -LiteralPath ("$repoRoot".Trim())).Path

function Get-IntegrationBranch {
  # The project's trunk: params.integration_branch in .mercury/config.json, else master (Mercury's single trunk).
  $configPath = Join-Path $repoRoot ".mercury\\config.json"
  $branch = "master"
  if (Test-Path -LiteralPath $configPath) {
    try {
      $raw = Get-Content -LiteralPath $configPath -Raw -Encoding UTF8
      $config = $raw | ConvertFrom-Json
    } catch {
      throw "Unable to read .mercury/config.json."
    }
    # pwsh 7 unwraps a one-element top-level list, so the text itself must open an object.
    if ("$raw".TrimStart().StartsWith('{') -eq $false -or $config -isnot [System.Management.Automation.PSCustomObject]) {
      throw "Unable to read .mercury/config.json: its top level is not a JSON object."
    }
    $paramsProperty = $config.PSObject.Properties["params"]
    if ($null -ne $paramsProperty -and $paramsProperty.Value -is [pscustomobject]) {
      $branchProperty = $paramsProperty.Value.PSObject.Properties["integration_branch"]
      if ($null -ne $branchProperty) { $branch = [string]$branchProperty.Value }
    }
  }
  if ($branch -notmatch '^[A-Za-z0-9][A-Za-z0-9._/-]*$' -or $branch -match '\.\.' -or $branch.EndsWith('/')) {
    throw "params.integration_branch '$branch' in .mercury/config.json is not a plain branch name."
  }
  return $branch
}
$guardScript = Join-Path $scriptDir "guard.ps1"
$powerShellHost = [System.Diagnostics.Process]::GetCurrentProcess().MainModule.FileName

function Invoke-Guard {
  param(
    [string]$GuardAction,
    [string]$PushCommandText
  )

  $cmd = @("-ExecutionPolicy", "Bypass", "-File", $guardScript, $GuardAction)
  if ($GuardAction -eq "pre-push" -and -not [string]::IsNullOrWhiteSpace($PushCommandText)) {
    $cmd += @("-PushCommand", $PushCommandText)
  }

  & $powerShellHost @cmd
  if ($LASTEXITCODE -ne 0) {
    throw "Guard action '$GuardAction' failed."
  }
}

function Assert-PushTargets {
  # The guard reads only the words of the command; what a push really updates also depends on push.default,
  # remote.<name>.push and refspec patterns (#772). Ask Git: a dry run lists every remote ref the push would update,
  # one "<flag>\t<from>:<to>\t<summary>" line each. Refuse a protected target, a forced update (+) and a deletion (-).
  # The dry run drops -u/--set-upstream so it changes no configuration, -q/--quiet because a quiet push prints no
  # status lines, and runs no pre-push hook (--no-verify): the real push runs it once.
  param([string[]]$PushArgs)

  # Git parses options left to right and the last one wins, so an argument could switch the dry run back into a real
  # push (--no-dry-run or any abbreviation of it), and after "--" nothing is an option any more. Refuse both.
  foreach ($arg in $PushArgs) {
    if ($arg -ceq "--" -or $arg -match '^--no-d') {
      throw "Push argument '$arg' is not allowed: it could turn the target check into a real push."
    }
  }
  $dryArgs = @()
  # Options that take the next argument as their value: the value is copied as it is, never read as an option.
  $takesValue = @("-o", "--push-option", "--repo", "--receive-pack", "--exec")
  $copyNext = $false
  foreach ($arg in $PushArgs) {
    if ($copyNext) { $dryArgs += $arg; $copyNext = $false; continue }
    if ($takesValue -ccontains $arg) { $dryArgs += $arg; $copyNext = $true; continue }
    if (@("-u", "--set-upstream", "-q", "--quiet") -ccontains $arg) { continue }
    if ($arg -cmatch '^-[A-Za-np-z]{2,}$') {  # not -o<value>, whose value must stay as it is
      # Combined short options such as -qu: drop q and u, keep the rest.
      $kept = ($arg.Substring(1).ToCharArray() | Where-Object { $_ -cne [char]'q' -and $_ -cne [char]'u' }) -join ""
      if ($kept) { $dryArgs += "-$kept" }
      continue
    }
    $dryArgs += $arg
  }
  if ($copyNext) {
    # The last argument is an option that needs a value. Git would read the --no-verify added below as that value and
    # the dry run would run the pre-push hook; the real push fails on the missing value anyway, so say it now (#775).
    throw "Push option '$($PushArgs[-1])' needs a value; nothing was pushed."
  }
  # --no-verify comes after the caller's arguments so that a --verify among them cannot run the hook a second time;
  # with "--" refused above, everything after the arguments is still read as an option.
  $output = @(Invoke-Utf8Native "git" (@("-C", $repoRoot, "push", "--dry-run", "--porcelain") + $dryArgs + @("--no-verify")) -WithStderr)
  $dryExit = $LASTEXITCODE
  $protected = @(@("develop", "main", "master") + @(Get-IntegrationBranch) | Select-Object -Unique)
  # The remote's default branch as the clone records it, as guard.ps1 protects it (#832). Whether --quiet leaves
  # a clone with no origin/HEAD free of stderr output is unverified; the command's exit status is checked below.
  $remoteHead = Invoke-Utf8Native "git" @("-C", $repoRoot, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
  if ($LASTEXITCODE -eq 0 -and "$remoteHead".Trim() -match '^origin/(.+)$') {
    $protected = @($protected + $Matches[1] | Select-Object -Unique)
  }
  $updates = 0
  foreach ($line in $output) {
    $fields = "$line" -split "`t"
    if ($fields.Count -lt 3 -or $fields[0].Length -ne 1 -or -not $fields[1].Contains(":")) {
      continue
    }
    $flag = $fields[0]
    $target = $fields[1].Split(":", 2)[1]
    $branch = $target -replace "^refs/heads/", ""
    if ($protected -contains $branch) {
      throw "Push would update the protected branch '$branch': git push $($PushArgs -join ' ')"
    }
    if ($flag -eq "+") {
      throw "Push would force-update '$target'; forced updates are forbidden."
    }
    if ($flag -eq "-") {
      throw "Push would delete '$target'; deletions are forbidden."
    }
    $updates++
  }
  if ($dryExit -ne 0) {
    $reason = ($output | Where-Object { "$_" -notmatch "`t" } | ForEach-Object { "$_".Trim() } | Where-Object { $_ }) -join " | "
    throw "git push --dry-run failed (exit $dryExit); nothing was pushed. Git said: $reason"
  }
  if ($updates -eq 0) {
    throw "git push --dry-run named no remote ref to update; nothing was pushed."
  }
}

function Invoke-Git {
  param([string[]]$GitArgs, [switch]$Capture)

  # On Unix, PowerShell expands e.g. [id] before Git sees --literal-pathspecs (PowerShell#24178).
  if ($PSVersionTable.PSEdition -eq "Core" -and $GitArgs[0] -eq "--literal-pathspecs") {
    $start = [Diagnostics.ProcessStartInfo]::new("git")
    $start.UseShellExecute = $false
    $start.RedirectStandardOutput = $true
    $start.StandardOutputEncoding = [Text.Encoding]::UTF8
    foreach ($arg in $GitArgs) { $start.ArgumentList.Add($arg) }
    $process = [Diagnostics.Process]::Start($start)
    try {
      $output = $process.StandardOutput.ReadToEnd()
      $process.WaitForExit()
      if ($process.ExitCode -ne 0) { throw "Git failed (exit $($process.ExitCode))." }
      if ($output) { $output }
    } finally { $process.Dispose() }
    return
  }
  if ($Capture) { Invoke-Utf8Native "git" $GitArgs } else { & git @GitArgs }
  if ($LASTEXITCODE -ne 0) {
    throw "git command failed: git $($GitArgs -join ' ')"
  }
}

function Test-RegisteredSubmodule {
  param(
    [string]$Path,
    [System.IO.FileSystemInfo]$Item
  )

  # A directory may be staged only as a gitlink: its path must be a submodule `path` in the working-tree .gitmodules
  # (exact spelling) and it must be the root of its own Git work tree, not a link and not just a folder of this repository.
  $reparse = [System.IO.FileAttributes]::ReparsePoint
  if ($Item.Attributes -band $reparse) {
    return $false
  }

  $modulesFile = Join-Path $repoRoot ".gitmodules"
  if (-not (Test-Path -LiteralPath $modulesFile -PathType Leaf)) {
    return $false
  }
  # -Force: on Linux a dot file counts as hidden and Get-Item would not find it.
  if ((Get-Item -Force -LiteralPath $modulesFile).Attributes -band $reparse) {
    return $false
  }

  $registered = @()
  try {
    $lines = Invoke-Utf8Native "git" @("config", "--file", $modulesFile, "--get-regexp", '^submodule\..*\.path$')
  } catch {
    return $false  # a .gitmodules Git cannot parse registers nothing
  }
  if ($LASTEXITCODE -eq 0) {
    foreach ($line in @($lines)) {
      if ($line -match '^submodule\..+\.path (?<value>.+)$') {
        $registered += $Matches["value"]
      }
    }
  }
  $normalized = $Path.Replace("\", "/")
  if (-not ($registered -ccontains $normalized)) {
    return $false
  }

  try {
    $top = Invoke-Utf8Native "git" @("-C", $Item.FullName, "rev-parse", "--show-toplevel")
    if ($LASTEXITCODE -ne 0) {
      return $false
    }
  } catch {
    return $false
  }
  $topPath = [System.IO.Path]::GetFullPath(([string]$top).Trim()).TrimEnd("\", "/")
  $itemPath = [System.IO.Path]::GetFullPath($Item.FullName).TrimEnd("\", "/")
  if ([System.Environment]::OSVersion.Platform -eq [System.PlatformID]::Win32NT) {
    return ($topPath -ieq $itemPath)
  }
  return ($topPath -ceq $itemPath)
}

function Assert-ExplicitPaths {
  param([string[]]$Paths)

  if (-not $Paths -or $Paths.Count -eq 0) {
    throw "Provide at least one explicit path. Example: powershell -ExecutionPolicy Bypass -File $PSCommandPath add path/to/file"
  }

  $explicit = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
  foreach ($path in $Paths) {
    if ([string]::IsNullOrWhiteSpace($path)) {
      throw "Empty path arguments are not allowed."
    }

    if ($path -in @(".", "-A", "--all")) {
      throw "Broad staging arguments are forbidden: $path"
    }

    if ($path.StartsWith(":")) {
      throw "Pathspec magic is forbidden: $path"
    }

    if ($path -match '[*?]') {
      throw "Wildcard/pathspec patterns are forbidden: $path"
    }

    if ($path.EndsWith("\") -or $path.EndsWith("/")) {
      throw "Directories are not allowed in git-safe add. Pass explicit files only: $path"
    }

    $candidate = [IO.Path]::GetFullPath([IO.Path]::Combine($repoRoot, $path))
    [void]$explicit.Add($candidate)
    if (Test-Path -LiteralPath $candidate) {
      $item = Get-Item -Force -LiteralPath $candidate
      if ($item.PSIsContainer -and -not (Test-RegisteredSubmodule -Path $path -Item $item)) {
        throw "Directories are not allowed in git-safe add. Pass explicit files only (a registered submodule path from .gitmodules is the one exception): $path"
      }
    }

    if ($path.StartsWith("-")) {
      throw "Options are not allowed in git-safe add. Pass explicit repo paths only: $path"
    }
  }
  # Even a directory replaced by a file can select a whole subtree of tracked deletions.
  $list = @("--literal-pathspecs", "-C", $repoRoot, "ls-files", "-z")
  # Conversely, adding a new child can silently remove the indexed file at its parent path.
  if (Get-NulSeparated -GitArgs ($list + @("--killed", "--") + $Paths)) {
    throw "A requested file conflicts with another tracked path. Stage the deletion separately first."
  }
  $tracked = Get-NulSeparated -GitArgs ($list + "--" + $Paths)
  foreach ($entry in $tracked) {
    if (-not $explicit.Contains([IO.Path]::GetFullPath([IO.Path]::Combine($repoRoot, $entry)))) {
      throw "Pass explicit files only. The requested paths also select: $entry"
    }
  }
}

function Assert-CommitMessage {
  param([string]$CommitMessage)

  if ([string]::IsNullOrWhiteSpace($CommitMessage)) {
    throw "Commit message is required. Use -Message `"type(TASK-id): summary`" or -MessageFile <path>."
  }
}

function Read-CommitMessageFile {
  # A multi-line message comes from a file, read as UTF-8 (a byte order mark is dropped). The caller passes it to the
  # same check as -Message and to git through a UTF-8 copy in the Git directory, so the console code page never
  # touches it.
  param([string]$Path)

  # A relative path is read from the work tree this script guards, like the paths given to add, not from the caller's
  # current directory: a session in another checkout must not commit a same-named file from there.
  # On Windows "C:msg.txt" and "\msg.txt" count as rooted yet still depend on the caller's current drive or directory,
  # so they are refused: give a fully qualified path or one relative to the work tree.
  $onWindows = $PSVersionTable.PSEdition -eq "Desktop" -or $IsWindows
  if ($onWindows -and ($Path -match '^[A-Za-z]:(?![\\/])' -or $Path -match '^[\\/](?![\\/])')) {
    throw "Commit message file path depends on the current drive: $Path. Give a full path or one relative to the work tree."
  }
  $full = if ([System.IO.Path]::IsPathRooted($Path)) { $Path } else { Join-Path $repoRoot $Path }
  if (-not (Test-Path -LiteralPath $full -PathType Leaf)) {
    throw "Commit message file not found: $Path (looked for $full; a relative path is taken from the work tree root)"
  }
  # Read the raw bytes, drop only a UTF-8 byte order mark, and decode strictly: bytes that are not valid UTF-8 (a file
  # saved in a legacy ANSI code page, or UTF-16) are refused instead of being replaced with U+FFFD. ReadAllText is not
  # used because it detects any byte order mark and then decodes with a lenient decoder of its own.
  $bytes = [System.IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $full).Path)
  $start = if ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) { 3 } else { 0 }
  try {
    $text = [System.Text.UTF8Encoding]::new($false, $true).GetString($bytes, $start, $bytes.Length - $start)
  } catch [System.Text.DecoderFallbackException] {
    throw "Commit message file is not valid UTF-8: $Path. Save it as UTF-8 and retry."
  }
  if ([string]::IsNullOrWhiteSpace($text)) {
    throw "Commit message file is empty: $Path"
  }
  if ($text.Contains([char]0)) {
    # UTF-16 without a byte order mark can decode as UTF-8 when its text is ASCII: every other byte is NUL.
    throw "Commit message file is not valid UTF-8: $Path. Save it as UTF-8 and retry."
  }
  return $text
}

function Assert-HasStagedChanges {
  $staged = git -C $repoRoot diff --cached --name-only
  if ($LASTEXITCODE -ne 0) {
    throw "Unable to inspect staged changes."
  }

  # A merge left by `sync` may bring nothing the branch lacks, and still has to be concluded.
  if ([string]::IsNullOrWhiteSpace(($staged -join "")) -and -not (Test-GitPath -Name "MERGE_HEAD")) {
    throw "No staged changes found. Stage explicit files with git-safe add first."
  }
}

function Get-GitPath {
  param([string]$Name)

  $path = Invoke-Utf8Native "git" @("-C", $repoRoot, "rev-parse", "--git-path", $Name)
  if ($LASTEXITCODE -ne 0) {
    throw "Unable to locate $Name in the Git directory."
  }
  if (-not [System.IO.Path]::IsPathRooted($path)) {
    $path = Join-Path $repoRoot $path
  }
  return $path
}

function Test-GitPath {
  param([string]$Name)

  return (Test-Path -LiteralPath (Get-GitPath -Name $Name))
}

# The merge that sync, pull or merge left uncommitted is remembered by the commit in MERGE_HEAD and that file's last
# write time, so that abort-sync abandons only a merge this script started, not one of the same commit redone by hand.
# A stale record is harmless: it is compared with the merge actually in progress.
$mergeRecordName = "mercury-git-safe-merge"

function Get-MergeRecord {
  # "<commit> <last write time>" of the merge in progress; empty without one, or when it merges several commits.
  $path = Get-GitPath -Name "MERGE_HEAD"
  if (-not (Test-Path -LiteralPath $path)) { return "" }
  $heads = @(Get-Content -LiteralPath $path | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
  if ($heads.Count -ne 1) { return "" }
  return "$($heads[0].Trim()) $([System.IO.File]::GetLastWriteTimeUtc($path).Ticks)"
}

function Save-MergeRecord {
  $record = Get-MergeRecord
  if ($record) { [System.IO.File]::WriteAllText((Get-GitPath -Name $mergeRecordName), $record) }
}

function Test-RemoteBranch {
  # True when origin has the branch, false when it has not; throws when origin cannot be read. Read through
  # Invoke-Utf8Native -WithStderr: under Windows PowerShell 5.1 a redirected stderr line would otherwise stop the script.
  param([string]$Name)

  $null = Invoke-Utf8Native "git" @("-C", $repoRoot, "ls-remote", "--exit-code", "--heads", "origin", "refs/heads/$Name") -WithStderr
  if ($LASTEXITCODE -eq 0) { return $true }
  if ($LASTEXITCODE -eq 2) { return $false }
  throw "Unable to read origin (git ls-remote exit $LASTEXITCODE). Nothing was changed."
}

function Get-RemoteDefaultBranch {
  # The branch origin's HEAD points at, read from origin itself (the local refs/remotes/origin/HEAD can be stale or
  # absent). Throws when origin cannot be read or names no default branch.
  $lines = @(Invoke-Utf8Native "git" @("-C", $repoRoot, "ls-remote", "--symref", "origin", "HEAD") -WithStderr)
  if ($LASTEXITCODE -ne 0) {
    throw "Unable to read origin (git ls-remote exit $LASTEXITCODE). Nothing was changed."
  }
  foreach ($line in $lines) {
    if ("$line" -cmatch '^ref: refs/heads/(\S+)\s+HEAD$') { return $Matches[1] }
  }
  throw "origin does not name a default branch. Nothing was changed."
}

function Get-NulSeparated {
  # The entries of a `-z` listing: names arrive unquoted, whatever characters they hold.
  param([string[]]$GitArgs)

  $raw = (@(Invoke-Git -GitArgs $GitArgs -Capture) -join "`n")
  return @($raw.Split([char]0) | Where-Object { $_ -ne "" })
}

function Assert-NoLocalFileInTheWay {
  # Git refuses a merge that would overwrite an untracked file, except an ignored one: a true merge replaces it
  # silently, and --no-overwrite-ignore only covers fast-forwards. So before a merge, the paths the other side has and
  # HEAD lacks are compared with the files Git itself lists as untracked, ignored ones included. Asking Git, not the
  # disk, keeps a tracked file out of it: on a case-insensitive file system a rename that only changes case would
  # otherwise look like a file in the way.
  param([string]$Ref, [string]$Label)

  $added = @(Get-NulSeparated -GitArgs @("-C", $repoRoot, "diff", "-z", "--name-only", "--no-renames", "--diff-filter=A", "HEAD", $Ref))
  if ($added.Count -eq 0) { return }
  # Only the top-level entries the other side adds under need listing; that keeps large ignored trees elsewhere out.
  # Exact, case-sensitive de-duplication: `Sort-Object -Unique` treats `Build` and `build` as one name, and where
  # they are two folders the dropped one would go unlisted.
  $topSet = New-Object "System.Collections.Generic.HashSet[string]" ([System.StringComparer]::Ordinal)
  foreach ($path in $added) { [void]$topSet.Add($path.Split("/")[0]) }
  $tops = @($topSet)
  $local = @(Get-NulSeparated -GitArgs (@("--literal-pathspecs", "-C", $repoRoot, "ls-files", "-z", "--others", "--") + $tops))
  if ($local.Count -eq 0) { return }
  $comparer = if ([System.IO.Path]::DirectorySeparatorChar -eq "\") { [System.StringComparer]::OrdinalIgnoreCase } else { [System.StringComparer]::Ordinal }
  $files = New-Object "System.Collections.Generic.HashSet[string]" ($comparer)
  $folders = New-Object "System.Collections.Generic.HashSet[string]" ($comparer)
  foreach ($path in $local) {
    [void]$files.Add($path)
    $cut = $path.LastIndexOf("/")
    while ($cut -gt 0) {
      if (-not $folders.Add($path.Substring(0, $cut))) { break }
      $cut = $path.LastIndexOf("/", $cut - 1)
    }
  }
  $inTheWay = New-Object "System.Collections.Generic.List[string]"
  foreach ($path in $added) {
    # The same path, a local file where the other side needs a folder, or a local folder where it needs a file.
    $hit = $files.Contains($path) -or $folders.Contains($path)
    $cut = $path.LastIndexOf("/")
    while (-not $hit -and $cut -gt 0) {
      $hit = $files.Contains($path.Substring(0, $cut))
      $cut = $path.LastIndexOf("/", $cut - 1)
    }
    if ($hit) { $inTheWay.Add($path) }
  }
  if ($inTheWay.Count -gt 0) {
    $shown = (@($inTheWay) | Select-Object -First 10) -join ", "
    throw "Merging $Label would overwrite local files that are not tracked here: $shown. Move them aside first. Nothing was changed."
  }
}

function Complete-GuardedMerge {
  # Merge $Commit into the current branch without committing, and report under the action's name. A commit, not a ref:
  # all worktrees share the refs, so a fetch in another one could move a ref between two steps.
  param([string]$Commit, [string]$Label, [string]$Verb)

  Assert-NoLocalFileInTheWay -Ref $Commit -Label $Label
  & git -C $repoRoot merge --no-ff --no-commit --no-autostash --no-overwrite-ignore $Commit
  $mergeExit = $LASTEXITCODE
  Save-MergeRecord
  $unmerged = @(git -C $repoRoot diff --name-only --diff-filter=U)
  if ($unmerged.Count -gt 0) {
    Write-Output "$Verb=conflicts"
    $unmerged | ForEach-Object { Write-Output "conflict: $_" }
    Write-Output "Resolve each file keeping the intent of both sides, stage it with git-safe add, review the result, run guard.ps1 mark-review, then git-safe commit."
    Write-Output "If the conflicts cannot be resolved, git-safe abort-sync abandons the merge and restores the branch (everything staged since the merge began is discarded)."
    exit 1
  }
  if ($mergeExit -ne 0 -or -not (Test-GitPath -Name "MERGE_HEAD")) {
    throw "git merge of $Label failed (exit $mergeExit)."
  }
  Write-Output "$Verb=merged"
  Write-Output "The merge is staged but not committed: review it, run guard.ps1 mark-review, then git-safe commit."
  exit 0
}

function Assert-NoOperationInProgress {
  param([string]$Command)

  foreach ($name in @("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "REBASE_HEAD", "rebase-merge", "rebase-apply", "BISECT_LOG")) {
    if (Test-GitPath -Name $name) {
      throw "Another Git operation is in progress ($name). Finish or abandon it before git-safe $Command."
    }
  }
}

function Assert-ReadyToSync {
  # Every state that a merge would mix into, or that a merge would leave half done, is refused before anything changes.
  param([string]$Command = "sync")
  Assert-NoOperationInProgress -Command $Command
  $changes = git -C $repoRoot status --porcelain --untracked-files=no
  if ($LASTEXITCODE -ne 0) {
    throw "Unable to inspect the working tree."
  }
  if (-not [string]::IsNullOrWhiteSpace(($changes -join ""))) {
    # Where Git cannot refresh the index (for example a sandbox user who does not own the worktree), a file whose
    # content did not change can still be listed. The hint applies only to a file changed in the work tree alone
    # (status " M"): for a file with staged changes, git-safe add could undo them (for example a staged removal).
    $listed = (@($changes) | Select-Object -First 10 | ForEach-Object { "[$("$_".Substring(0, 2))] $("$_".Substring(3))" }) -join "; "
    throw "The branch has staged or unstaged changes ($listed). Commit them through git-safe, or set them aside, before git-safe $Command. A file marked [ M] (changed in the work tree only) whose git diff shows no content change can be staged with git-safe add, then run git-safe $Command again; a file still listed after that has a real change."
  }
}

function Build-PushCommandText {
  param([string[]]$PushArgs)
  return ("git push " + ($PushArgs -join " ")).Trim()
}

if ($PSBoundParameters.ContainsKey("MessageFile") -and $Action -ne "commit") {
  throw "-MessageFile is valid only with the commit action."
}

if ($PSBoundParameters.ContainsKey("WorktreePath") -and $Action -ne "retire-worktree") {
  throw "-WorktreePath is valid only with retire-worktree."
}

switch ($Action) {
  "retire-worktree" {
    if (@($Arguments).Count -ne 3 -or $Message) {
      throw "Use retire-worktree <branch> <full-head> <merged-pr> [-WorktreePath <absolute-path>] after the owner releases it."
    }
    $branch, $head, $number = $Arguments
    if ($branch -cnotmatch '^[A-Za-z0-9][A-Za-z0-9._/-]*$' -or
        $head -cnotmatch '^([0-9a-f]{40}|[0-9a-f]{64})$' -or $number -notmatch '^[1-9][0-9]*$') {
      throw "Retirement requires a plain branch, full commit ID, and merged PR number."
    }
    $callerPath = $ExecutionContext.SessionState.Path.CurrentFileSystemLocation.ProviderPath

    function Confirm-BranchTip {
      $tip = Invoke-Utf8Native "git" @("-C", $repoRoot, "rev-parse", "--verify", "refs/heads/$branch")
      if ($LASTEXITCODE -ne 0 -or "$tip".Trim() -cne $head) {
        throw "The branch no longer has the released tip. Keep the branch."
      }
    }

    function Stop-RetirementAudit([string]$Reason) {
      # Avoid PowerShell's exception dump and never print the raw report, paths or stderr.
      [Console]::Error.WriteLine("Retirement audit before $stage ($python, exit $auditExit): $Reason. Preserve remaining work.")
      exit 1
    }

    # Resolve once for all checks. On Windows OS may be missing and python3 may be a Store alias.
    $stage = if ($WorktreePath) { "worktree removal" } else { "branch deletion" }
    $auditExit = "unavailable"
    $candidates = if ([Environment]::OSVersion.Platform -eq [PlatformID]::Win32NT) { "python" } else { "python3", "python" }
    foreach ($python in $candidates) {
      $exe = Get-Command $python -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
      if ($exe) { break }
    }
    if (!$exe) { Stop-RetirementAudit "launch failed (command not found)" }

    function Confirm-Retirement([string]$ExpectedPath) {
      $stage = if ($ExpectedPath) { "worktree removal" } else { "branch deletion" }
      $auditExit = "unavailable"
      $audit = Join-Path $scriptDir "worktree_audit.py"
      $auditArgs = @("-B", $audit, "--json", "--guard", "--released", $branch, $head, $number)
      if ($ExpectedPath) { $auditArgs += @("--released-path", $ExpectedPath, "--caller-path", $callerPath) }
      Push-Location -LiteralPath $repoRoot
      try {
        # Only stdout carries the audit protocol. Never retry a failed check with a different interpreter.
        $PSNativeCommandUseErrorActionPreference = $false
        # Windows PowerShell 5.1 treats redirected native stderr as a terminating error under Stop.
        $ErrorActionPreference = "SilentlyContinue"
        $raw = Invoke-Utf8Native $exe.Path $auditArgs
        $auditExit = $LASTEXITCODE
      } catch {
        Stop-RetirementAudit "launch failed"
      } finally {
        $ErrorActionPreference = "Stop"
        Pop-Location
      }

      $json = $raw -join [Environment]::NewLine
      if ($auditExit -eq 0) {
        # ConvertFrom-Json accepts duplicate keys and, on some hosts, trailing commas.
        # Require a single exact success record for the operation we requested.
        $expected = if ($ExpectedPath) { '{"retire":"worktree"}' } else { '{"retire":"branch"}' }
        if (![string]::Equals($json, $expected, [StringComparison]::Ordinal)) {
          Stop-RetirementAudit "invalid JSON success record"
        }
        return
      }

      $reason = if (!$json) { "nonzero exit without audit output" } else { "nonzero exit" }
      if ($auditExit -eq 2) {
        switch -CaseSensitive ($json) {
          '{"error":"arguments"}'   { $reason = "invalid audit arguments" }
          '{"error":"unavailable"}' { $reason = "audit inventory unavailable" }
          '{"error":"branch-changed"}'       { $reason = "local branch changed during the PR lookup" }
          '{"error":"registration-changed"}' { $reason = "worktree registration or tip changed during the PR lookup" }
          '{"error":"wrong-checkout"}'       { $reason = "retirement requires the main checkout" }
          '{"error":"no-checkout"}'          { $reason = "main checkout unavailable" }
          '{"error":"git-overrides"}'        { $reason = "inherited Git overrides" }
          '{"error":"deadline"}'             { $reason = "inventory deadline reached" }
          '{"error":"configuration"}'        { $reason = "invalid or unreadable configuration" }
          '{"error":"linked"}'               { $reason = "linked or reparse path" }
          '{"error":"worktree-root"}'        { $reason = "worktree root not inspectable" }
          '{"error":"ownership"}'            { $reason = "task ownership not inspectable" }
          '{"error":"git"}'                  { $reason = "Git command failed or timed out" }
          '{"error":"mismatch"}'    { $reason = "release target mismatch" }
        }
      }
      # Parsing a refusal can only select a fixed diagnostic. Never expose the raw parser exception.
      if ($auditExit -eq 1 -and $json) {
        try {
          $reported = ($json | ConvertFrom-Json -ErrorAction Stop).entries[0].reason
          foreach ($safe in @(
            "Git worktree is locked or prunable", "worktree path differs from the recorded release",
            "Leave the released worktree and its subdirectories before retiring it.",
            "worktree contains changes or ignored content", "worktree changes appeared during revalidation",
            "conflicting owner markers", "released worktree registration disappeared", "Git operation in progress",
            "branch/checkout association changed or is ambiguous", "worktree identity changed or differs from Git's registration",
            "PR state unknown", "open PR", "noncanonical worktree", "linked or reparse path",
            "cannot verify the caller's working directory", "noncanonical task worktree or .worktrees directory",
            "could not inspect worktree paths", "worktree path check timed out", "untracked or changed symlink",
            "could not inspect a submodule path", "could not read indexed symlink targets",
            "checked-out submodule; use the project's verified submodule cleanup",
            "submodule repository data; use the project's verified submodule cleanup",
            "worktree index has skip-worktree entries; cleanliness cannot be verified",
            "worktree index has assume-unchanged entries; cleanliness cannot be verified",
            "worktree index has assume-unchanged and skip-worktree entries; cleanliness cannot be verified",
            "release tip does not match the local branch", "default branch could not be verified on GitHub",
            "no matching merged PR for the released tip and an allowed base branch", "protected branch"
          )) {
            if ($reported -is [string] -and $safe -ceq $reported) { $reason = $safe.TrimEnd("."); break }
          }
        } catch { $reason = "nonzero exit without a valid refusal report" }
      }
      Stop-RetirementAudit $reason
    }

    if ($WorktreePath) {
      Confirm-Retirement $WorktreePath
      Invoke-Git -GitArgs @("-C", $repoRoot, "worktree", "remove", "--", $WorktreePath)
      if (Test-Path -LiteralPath $WorktreePath) {
        throw "The worktree path remains after Git removal. Keep the branch and inspect the remaining path."
      }
    }

    Confirm-Retirement
    Confirm-BranchTip
    # The reason for a refusal decides what follows, so Git must give it in English.
    $locale = $env:LC_ALL
    try {
      $env:LC_ALL = "C"
      $deleted = @(Invoke-Utf8Native "git" @("-C", $repoRoot, "branch", "-d", "--", $branch) -WithStderr)
      $deleteExit = $LASTEXITCODE
    } finally {
      $env:LC_ALL = $locale
    }
    $deleted | Write-Output
    if ($deleteExit -ne 0) {
      if (-not ($deleted -match "^error: the branch '.+' is not fully merged")) {
        # For example a worktree that is rebasing or bisecting the branch, which the audit sees only as detached.
        throw "Git refused to delete the branch for the reason above. Keep the branch."
      }
      # Squash/rebase: Git has just found no worktree that uses the branch. Now it compares the tip and deletes in one step.
      Invoke-Git -GitArgs @("-C", $repoRoot, "update-ref", "--no-deref", "-d", "refs/heads/$branch", $head)
      Write-Output "Deleted branch $branch (was $head)."
      # Unlike git branch, update-ref leaves the branch's configuration; without any, this fails and that is fine.
      $null = Invoke-Utf8Native "git" @("-C", $repoRoot, "config", "--remove-section", "branch.$branch") -WithStderr
    }
    exit 0
  }
  "add" {
    Invoke-Guard -GuardAction "pre-stage"
    Assert-ExplicitPaths -Paths $Arguments
    $gitArgs = @("--literal-pathspecs", "-C", $repoRoot, "add", "--") + $Arguments
    Invoke-Git -GitArgs $gitArgs
    exit 0
  }
  "commit" {
    if ($Arguments) { throw "commit does not accept trailing arguments." }
    $fromFile = $PSBoundParameters.ContainsKey("MessageFile")
    if ($fromFile -eq $PSBoundParameters.ContainsKey("Message")) {
      throw "Give exactly one of -Message and -MessageFile."
    }
    if ($fromFile) {
      if ([string]::IsNullOrWhiteSpace($MessageFile)) {
        throw "-MessageFile needs a path."
      }
      $Message = Read-CommitMessageFile -Path $MessageFile
    }
    Assert-CommitMessage -CommitMessage $Message
    Invoke-Guard -GuardAction "pre-commit"
    Assert-HasStagedChanges
    # Keep quotes in the message out of Windows PowerShell native argument parsing.
    $messageCopy = Get-GitPath -Name ("mercury-commit-message-" + [guid]::NewGuid().ToString("N"))
    $created = $false
    try {
      $stream = [System.IO.File]::Open($messageCopy, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write)
      $created = $true
      try {
        $bytes = [System.Text.UTF8Encoding]::new($false).GetBytes($Message)
        $stream.Write($bytes, 0, $bytes.Length)
      } finally {
        $stream.Dispose()
      }
      # The bytes are UTF-8, so the commit is recorded as UTF-8 whatever i18n.commitEncoding the repository sets;
      # otherwise Git would label UTF-8 bytes with another encoding and readers would decode them wrongly.
      Invoke-Git -GitArgs @("-C", $repoRoot, "-c", "i18n.commitEncoding=UTF-8", "commit", "-F", $messageCopy)
    } finally {
      if ($created) { Remove-Item -LiteralPath $messageCopy -ErrorAction SilentlyContinue }
    }
    try {
      if (-not (Test-GitPath -Name "MERGE_HEAD")) {
        # The merge this script started, if any, is concluded: its record must not outlive it.
        Remove-Item -LiteralPath (Get-GitPath -Name $mergeRecordName) -ErrorAction SilentlyContinue
      }
    } catch {
      # Housekeeping only: a commit that succeeded is never reported as failed over it.
    }
    try {
      Invoke-Guard -GuardAction "clear-review"
    } catch {
      Write-Warning "Commit succeeded, but review flag cleanup failed: $($_.Exception.Message)"
    }
    exit 0
  }
  "push" {
    if (-not $Arguments -or $Arguments.Count -eq 0) {
      # Without arguments, push the current branch only when its upstream is the branch of the same name on its
      # remote; the push is then spelled out as "<remote> <branch>" and checked like any explicit push. Anything
      # else needs explicit arguments.
      $headRef = "$(Invoke-Utf8Native "git" @("-C", $repoRoot, "symbolic-ref", "--quiet", "HEAD"))".Trim()
      $current = if ($headRef.StartsWith("refs/heads/")) { $headRef.Substring(11) } else { "" }
      $upRemote = ""
      $upstream = ""
      if ($current) {
        $upRemote = "$(Invoke-Utf8Native "git" @("-C", $repoRoot, "config", "--get", "branch.$current.remote"))".Trim()
        # The same full name as "git rev-parse --symbolic-full-name @{upstream}", but empty instead of an error on
        # stderr when there is none (Windows PowerShell 5.1 can stop the script on native stderr).
        $upstream = "$(Invoke-Utf8Native "git" @("-C", $repoRoot, "for-each-ref", "--format=%(upstream)", "refs/heads/$current"))".Trim()
      }
      if (-not $upRemote -or $upstream -cne "refs/remotes/$upRemote/$current") {
        throw "Provide explicit push arguments (this branch has no upstream of the same name). Example: powershell -ExecutionPolicy Bypass -File $PSCommandPath push -u origin feature/TASK-123"
      }
      $Arguments = @($upRemote, $current)
      Write-Output "push: no arguments given; pushing '$current' to its upstream of the same name."
    }

    $pushCommand = Build-PushCommandText -PushArgs $Arguments
    Invoke-Guard -GuardAction "pre-push" -PushCommandText $pushCommand
    Assert-PushTargets -PushArgs $Arguments
    $gitArgs = @("-C", $repoRoot, "push") + $Arguments
    Invoke-Git -GitArgs $gitArgs
    exit 0
  }
  "sync" {
    $trunk = Get-IntegrationBranch
    $trunkRef = "refs/remotes/origin/$trunk"
    # Merge the latest trunk into the current task branch (#716). The base is always origin/<integration branch> (params.integration_branch, master in Mercury);
    # the merge is never committed, pushed or replayed here: the result is reviewed and concluded with git-safe commit.
    if (($Arguments -and $Arguments.Count -gt 0) -or -not [string]::IsNullOrEmpty($Message)) {
      throw "git-safe sync takes no arguments: it always merges origin/$trunk into the current task branch."
    }
    Invoke-Guard -GuardAction "pre-stage"
    Assert-ReadyToSync
    Invoke-Git -GitArgs @("-C", $repoRoot, "fetch", "--no-tags", "--no-recurse-submodules", "origin", "+refs/heads/${trunk}:$trunkRef")
    $target = (git -C $repoRoot rev-parse --verify $trunkRef).Trim()
    & git -C $repoRoot merge-base --is-ancestor $target HEAD
    if ($LASTEXITCODE -eq 0) {
      Write-Output "sync=up-to-date"
      exit 0
    }
    Complete-GuardedMerge -Commit $target -Label "origin/$trunk" -Verb "sync"
  }
  "pull" {
    # Bring the current task branch up to origin/<the same branch> (#783): commits that reached the remote branch
    # without passing through this worktree, such as a helper pull request merged into it or a second session's push.
    # A fast-forward when this branch has no commits of its own; otherwise a merge left uncommitted, concluded like sync.
    if (($Arguments -and $Arguments.Count -gt 0) -or -not [string]::IsNullOrEmpty($Message)) {
      throw "git-safe pull takes no arguments: it always brings the current task branch up to the branch of the same name on origin."
    }
    Invoke-Guard -GuardAction "pre-stage"
    Assert-ReadyToSync -Command "pull"
    $branch = "$(git -C $repoRoot symbolic-ref --quiet --short HEAD)".Trim()
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($branch)) {
      throw "git-safe pull needs a checked-out task branch."
    }
    $remoteRef = "refs/remotes/origin/$branch"
    if (-not (Test-RemoteBranch -Name $branch)) {
      throw "origin has no branch '$branch'; there is nothing to pull. Nothing was changed."
    }
    Invoke-Git -GitArgs @("-C", $repoRoot, "fetch", "--no-tags", "--no-recurse-submodules", "origin", "+refs/heads/${branch}:$remoteRef")
    $before = (git -C $repoRoot rev-parse HEAD).Trim()
    $target = (git -C $repoRoot rev-parse --verify $remoteRef).Trim()
    & git -C $repoRoot merge-base --is-ancestor $target HEAD
    if ($LASTEXITCODE -eq 0) {
      Write-Output "pull=up-to-date"
      Write-Output "head=$before"
      exit 0
    }
    & git -C $repoRoot merge-base --is-ancestor HEAD $target
    if ($LASTEXITCODE -eq 0) {
      # --no-autostash: with merge.autoStash set, Git would stash local changes, move HEAD and possibly leave them stashed.
      & git -C $repoRoot merge --ff-only --no-autostash --no-overwrite-ignore --quiet $target
      if ($LASTEXITCODE -ne 0 -or (git -C $repoRoot rev-parse HEAD).Trim() -ne $target) {
        throw "The fast-forward to origin/$branch was refused, usually because it would overwrite an untracked or ignored local file. HEAD was not moved; check git status."
      }
      Write-Output "pull=fast-forwarded"
      Write-Output "from=$before"
      Write-Output "head=$target"
      exit 0
    }
    # Both sides have commits (also after the remote branch was rewritten): stop as a merge for review.
    Complete-GuardedMerge -Commit $target -Label "origin/$branch" -Verb "pull"
  }
  "merge" {
    # Merge another task branch into the current one (#783), for example a helper branch whose work belongs in this
    # task: `merge <branch>` takes the local branch, `merge origin/<branch>` fetches and takes the remote one. Never
    # committed here; concluded like sync. The trunk comes in through sync, this branch's own remote through pull.
    if (-not [string]::IsNullOrEmpty($Message) -or -not $Arguments -or $Arguments.Count -ne 1) {
      throw "git-safe merge takes exactly one argument: <branch> for a local task branch, or origin/<branch> for one on origin."
    }
    $source = [string]$Arguments[0]
    if ($source -cnotmatch '^(origin/)?[A-Za-z0-9][A-Za-z0-9._-]*(/[A-Za-z0-9][A-Za-z0-9._-]*)*\z' -or $source.Contains("..") -or $source.EndsWith(".lock")) {
      throw "git-safe merge takes a plain branch name (letters, digits, '.', '_', '-', '/'), optionally prefixed with origin/."
    }
    Invoke-Guard -GuardAction "pre-stage"
    Assert-ReadyToSync -Command "merge"
    $trunk = Get-IntegrationBranch
    $branch = "$(git -C $repoRoot symbolic-ref --quiet --short HEAD)".Trim()
    $fromOrigin = $source.StartsWith("origin/")
    $name = if ($fromOrigin) { $source.Substring(7) } else { $source }
    if (@("develop", "main", "master", $trunk) -contains $name) {
      # One protected branch may come in (#793): origin's default branch when the project integrates elsewhere, so a
      # pull request that releases the integration branch into the default branch can take in what only the default
      # branch has. Only the copy on origin, and only when origin itself names that branch as its default.
      $defaultBranch = if ($fromOrigin -and $name -cne $trunk) { Get-RemoteDefaultBranch } else { "" }
      if ($name -cne $defaultBranch) {
        throw "git-safe merge does not take a protected branch. Use git-safe sync for origin/$trunk."
      }
    }
    if ($name -ceq $branch) {
      throw "'$name' is the current branch. Use git-safe pull to take in its commits from origin."
    }
    if ($fromOrigin) {
      if (-not (Test-RemoteBranch -Name $name)) {
        throw "origin has no branch '$name'. Nothing was changed."
      }
      $ref = "refs/remotes/origin/$name"
      Invoke-Git -GitArgs @("-C", $repoRoot, "fetch", "--no-tags", "--no-recurse-submodules", "origin", "+refs/heads/${name}:$ref")
    } else {
      $ref = "refs/heads/$name"
      & git -C $repoRoot show-ref --verify --quiet $ref
      if ($LASTEXITCODE -ne 0) {
        throw "There is no local branch '$name'. For a branch on origin, name it origin/$name. Nothing was changed."
      }
    }
    $target = (git -C $repoRoot rev-parse --verify $ref).Trim()
    & git -C $repoRoot merge-base --is-ancestor $target HEAD
    if ($LASTEXITCODE -eq 0) {
      Write-Output "merge=up-to-date"
      exit 0
    }
    Complete-GuardedMerge -Commit $target -Label $source -Verb "merge"
  }
  "abort-sync" {
    # Abandon a merge that sync, pull or merge left unconcluded (#719, #783); raw `git merge --abort` stays forbidden.
    # Only a merge this script recorded when it started it is abandoned, so this never discards some other operation.
    if (($Arguments -and $Arguments.Count -gt 0) -or -not [string]::IsNullOrEmpty($Message)) {
      throw "git-safe abort-sync takes no arguments: it abandons the merge that git-safe sync, pull or merge started."
    }
    Invoke-Guard -GuardAction "pre-stage"
    if (-not (Test-GitPath -Name "MERGE_HEAD")) {
      throw "No merge is in progress; there is nothing for git-safe abort-sync to abandon."
    }
    $current = Get-MergeRecord
    $recordPath = Get-GitPath -Name $mergeRecordName
    $saved = if (Test-Path -LiteralPath $recordPath) { "$(Get-Content -LiteralPath $recordPath -Raw -Encoding UTF8)".Trim() } else { "" }
    # A record of the commit alone comes from the release before this one, which may have started the sync that brings
    # this script in.
    if (-not $current -or @($current, $current.Split(" ")[0]) -cnotcontains $saved) {
      throw "The merge in progress was not started by git-safe sync, pull or merge; abandon it by hand or ask the user."
    }
    Invoke-Git -GitArgs @("-C", $repoRoot, "merge", "--abort")
    Remove-Item -LiteralPath (Get-GitPath -Name $mergeRecordName) -ErrorAction SilentlyContinue
    Write-Output "sync=aborted"
    Write-Output "head=$((git -C $repoRoot rev-parse HEAD).Trim())"
    exit 0
  }
  "fast-forward" {
    $trunk = Get-IntegrationBranch
    $trunkRef = "refs/remotes/origin/$trunk"
    # Bring the main checkout, the human reference where agents make no task changes, up to origin/<integration branch> (#741).
    # Only a fast-forward: no merge commit, no local commit dropped, no local change overwritten. It runs no guard
    # because the main checkout sits on the protected trunk by design; it refuses on any other branch, so a task
    # worktree is never touched.
    if (($Arguments -and $Arguments.Count -gt 0) -or -not [string]::IsNullOrEmpty($Message)) {
      throw "git-safe fast-forward takes no arguments: it always fast-forwards $trunk to origin/$trunk."
    }
    $branch = git -C $repoRoot symbolic-ref --quiet --short HEAD
    if ($LASTEXITCODE -ne 0 -or "$branch".Trim() -cne $trunk) {
      throw "git-safe fast-forward acts only on the integration branch '$trunk'; this checkout is on '$("$branch".Trim())'."
    }
    # Only the main checkout: a linked worktree that happens to sit on the trunk is someone's working copy.
    $gitDir = [System.IO.Path]::GetFullPath("$(Invoke-Utf8Native "git" @("-C", $repoRoot, "rev-parse", "--absolute-git-dir"))".Trim())
    $commonDir = [System.IO.Path]::GetFullPath("$(Invoke-Utf8Native "git" @("-C", $repoRoot, "rev-parse", "--path-format=absolute", "--git-common-dir"))".Trim())
    if ($gitDir.TrimEnd("\", "/") -ne $commonDir.TrimEnd("\", "/")) {
      throw "git-safe fast-forward acts only on the main checkout, not on a linked worktree."
    }
    Assert-NoOperationInProgress -Command "fast-forward"
    Invoke-Git -GitArgs @("-C", $repoRoot, "fetch", "--no-tags", "--no-recurse-submodules", "origin", "+refs/heads/${trunk}:$trunkRef")
    $before = (git -C $repoRoot rev-parse HEAD).Trim()
    $target = (git -C $repoRoot rev-parse --verify $trunkRef).Trim()
    if ($before -eq $target) {
      Write-Output "fast-forward=up-to-date"
      Write-Output "head=$before"
      exit 0
    }
    & git -C $repoRoot merge-base --is-ancestor HEAD $target
    if ($LASTEXITCODE -ne 0) {
      throw "$trunk has commits that origin/$trunk lacks; a fast-forward is impossible. HEAD was not moved (origin/$trunk was refreshed)."
    }
    # --no-autostash: with merge.autoStash set, Git would stash local changes, move HEAD and possibly leave them stashed.
    & git -C $repoRoot merge --ff-only --no-autostash --no-overwrite-ignore --quiet $target
    if ($LASTEXITCODE -ne 0 -or (git -C $repoRoot rev-parse HEAD).Trim() -ne $target) {
      throw "The fast-forward was refused, usually because it would overwrite local changes. HEAD was not moved; check git status."
    }
    Write-Output "fast-forward=updated"
    Write-Output "from=$before"
    Write-Output "head=$target"
    # Initialized submodules keep their checkout; report those whose recorded commit now differs. Reporting only: a
    # failure here must not turn a completed fast-forward into a failed run.
    try {
      foreach ($line in @(git -C $repoRoot submodule status 2>&1)) {
        if ("$line" -match '^\+[0-9a-f]+ (.+?)( \(.*\))?$') {
          Write-Output "submodule-differs: $($Matches[1])"
        }
      }
    } catch {
      Write-Output "submodule-status: unavailable ($($_.Exception.Message))"
    }
    exit 0
  }
}
