[CmdletBinding()]
param(
  [Parameter(Mandatory = $true, Position = 0)]
  [ValidateSet("status", "mark-review", "clear-review", "pre-stage", "pre-commit", "pre-push", "pre-merge")]
  [string]$Action,

  [string]$PushCommand,

  [int]$PullRequestNumber,

  [string]$NativeReviewReceipt
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$nativeReceiptSpecified = $PSBoundParameters.ContainsKey("NativeReviewReceipt")
if ($nativeReceiptSpecified -and $Action -ne "pre-merge") {
  throw "-NativeReviewReceipt is valid only with the pre-merge action."
}
if ($nativeReceiptSpecified -and [string]::IsNullOrWhiteSpace($NativeReviewReceipt)) {
  throw "-NativeReviewReceipt must name a local JSON receipt file."
}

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
  param([string]$Command, [string[]]$NativeArgs)

  $previousEncoding = [Console]::OutputEncoding
  $switched = $false
  try {
    [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $switched = $true
  } catch {
    $switched = $false
  }
  try {
    & $Command @NativeArgs 2>$null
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
  $configPath = Join-Path $repoRoot ".mercury\config.json"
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
function Test-PackSelected {
  # True when .mercury/config.json selects the pack (its "packs" list), as tools/mercury.py installs it.
  param([string]$Pack)
  $configPath = Join-Path $repoRoot ".mercury\config.json"
  if (-not (Test-Path -LiteralPath $configPath)) { return $false }
  try {
    $config = Get-Content -LiteralPath $configPath -Raw -Encoding UTF8 | ConvertFrom-Json
  } catch {
    throw "Unable to read .mercury/config.json."
  }
  if ($null -eq $config -or $config -is [array]) { return $false }
  return ($config.PSObject.Properties.Name -contains "packs") -and (@($config.packs) -contains $Pack)
}

function Get-ReviewExemptPaths {
  # params.review_exempt_paths in .mercury/config.json (Mercury #833): directory prefixes, each ending in "/", whose
  # files may change after the independent review without a new one. Absent or empty means none: a receipt must then
  # name the current HEAD, as before. A malformed value stops the check (tools/mercury.py refuses it as well).
  # The list is read from the reviewed commit, not the work tree, so an uncommitted edit cannot widen it; a commit
  # that changes the list changes .mercury/, which can never be exempt.
  param([string]$Commit)

  if ($Commit -cnotmatch '^([0-9a-f]{40}|[0-9a-f]{64})$') { return ,@() }
  $text = @(Invoke-Utf8Native "git" @("-C", $repoRoot, "show", "${Commit}:.mercury/config.json"))
  if ($LASTEXITCODE -ne 0) { return ,@() }  # no such commit, or no configuration in it
  try {
    $config = ($text -join "`n") | ConvertFrom-Json
  } catch {
    throw "Unable to read .mercury/config.json of the reviewed head $Commit."
  }
  if ($null -eq $config -or $config -is [array] -or $null -eq $config.PSObject.Properties["params"] -or
      $config.params -isnot [pscustomobject] -or $null -eq $config.params.PSObject.Properties["review_exempt_paths"]) {
    return ,@()
  }
  $value = $config.params.review_exempt_paths
  if ($null -eq $value -or $value -isnot [array] -or $value.Count -gt 20) {
    throw "params.review_exempt_paths in .mercury/config.json must be a list of at most 20 directory prefixes."
  }
  $seen = [System.Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
  foreach ($prefix in $value) {
    # Plain segments that do not start with a dot (so no ".", ".." or hidden directory), joined by "/", ending in "/";
    # distinct (case-sensitive), as tools/mercury.py requires.
    if ($prefix -isnot [string] -or $prefix -cnotmatch '^([A-Za-z0-9_][A-Za-z0-9._-]*/)+\z' -or -not $seen.Add($prefix)) {
      throw "params.review_exempt_paths in .mercury/config.json: '$prefix' is not a distinct directory prefix such as 'tests/'."
    }
  }
  return ,@($value)
}

function Assert-ReviewExemptChanges {
  # The receipt names an earlier commit. Accept it only when that commit is an ancestor of HEAD and every file that any
  # commit since then changed lies under params.review_exempt_paths; otherwise the current HEAD needs its own review.
  param([string]$ReviewedHead, [string]$Head, [string[]]$Exempt)

  $stale = "Native review receipt head does not match the current HEAD."
  $null = Invoke-Utf8Native "git" @("-C", $repoRoot, "merge-base", "--is-ancestor", $ReviewedHead, $Head)
  if ($LASTEXITCODE -ne 0) {
    throw "$stale The reviewed head $ReviewedHead is not an ancestor of it (a rewritten branch?); review the current HEAD."
  }
  # A merge (a sync with the integration branch) can bring in or drop the integration branch's changes without them
  # showing in the diff of the two commits, for example a conflict resolved by keeping the reviewed version (Argus on
  # #839). Any merge commit since the reviewed head therefore needs a review of the current HEAD.
  $merges = @(Invoke-Utf8Native "git" @("-C", $repoRoot, "rev-list", "--merges", "${ReviewedHead}..${Head}") |
    Where-Object { "$_" -ne "" })
  if ($LASTEXITCODE -ne 0) {
    throw "Unable to list the merge commits since the reviewed head $ReviewedHead."
  }
  if ($merges.Count -gt 0) {
    throw "$stale A merge commit came in since the reviewed head $ReviewedHead ($($merges[0])), so the current HEAD needs its own review."
  }
  $commits = @(Invoke-Utf8Native "git" @("-C", $repoRoot, "rev-list", "${ReviewedHead}..${Head}"))
  if ($LASTEXITCODE -ne 0) {
    throw "Unable to list the commits since the reviewed head $ReviewedHead."
  }
  # Commit by commit: a change that a later commit undoes does not show between the two ends (#900). NUL-separated
  # names, taken as they are; both sides of a rename; submodule pointers even where .gitmodules says ignore = all
  # (Argus on #839).
  $files = @($commits | ForEach-Object {
    $names = @(Invoke-Utf8Native "git" @("-C", $repoRoot, "diff-tree", "-r", "--no-commit-id", "--no-renames",
      "--ignore-submodules=none", "--no-ext-diff", "--name-only", "-z", $_))
    if ($LASTEXITCODE -ne 0) {
      throw "Unable to list the files changed by commit $_."
    }
    ($names -join "`n") -split "`0"
  } | Where-Object { $_ -ne "" } | Select-Object -Unique)
  # Conservative review policy: these instruction-name suffixes and any path with a segment that starts with a dot
  # are not exempt, even under a listed prefix (Argus on #839). This list is not a guarantee that every host loads
  # each filename at every path.
  $instructionFiles = @("AGENTS.md", "AGENTS.override.md", "CLAUDE.md", "CLAUDE.local.md")
  $outside = @($files | Where-Object {
    $file = $_
    $segments = @($file -split "/")
    $underPrefix = @($exempt | Where-Object { $file.StartsWith($_, [StringComparison]::Ordinal) }).Count -gt 0
    $ruleText = ($instructionFiles -contains $segments[-1]) -or
      (@($segments | Where-Object { $_.StartsWith(".") }).Count -gt 0)
    -not $underPrefix -or $ruleText
  })
  if ($outside.Count -gt 0) {
    throw "$stale Commits since the reviewed head $ReviewedHead changed files outside params.review_exempt_paths ($($exempt -join ', ')), so the current HEAD needs its own review: $($outside -join ', ')"
  }
  Write-Output "native_review_receipt=accepted_by_review_exempt_paths (reviewed head $ReviewedHead is an ancestor of HEAD; every file changed since then lies under $($exempt -join ', '))"
  foreach ($file in $files) { Write-Output "review_exempt_file=$file" }
}

function Assert-KbPullRequestBody {
  # The kb pack's merge gate (Issue #736): the PR names its Issue and states its knowledge-base impact.
  param([int]$Number, [AllowNull()][string]$Body)
  # Text inside HTML comments is the template's guidance, not the author's statement.
  $text = if ($null -eq $Body) { "" } else { $Body -replace '(?s)<!--.*?-->', '' }
  if ($text -notmatch '(?im)\b(close[sd]?|fix(e[sd])?|resolve[sd]?|refs)\s+([\w.-]+/[\w.-]+)?#\d+') {
    throw "PR #$Number does not reference its Issue (Closes, Fixes, Resolves or Refs #N in the description)."
  }
  if ($text -notmatch '(?m)^[ \t]*KB:[ \t]*\S') {
    throw "PR #$Number has no 'KB:' line: name the knowledge-base documents it updated, or write 'KB: no impact' and why."
  }
}

function Assert-OpenPullRequestBody {
  # Every project with git-safe needs a machine-readable scope statement; this does not depend on the kb pack.
  param([int]$Number, [AllowNull()][string]$Body)
  $text = if ($null -eq $Body) { "" } else { $Body -replace '(?s)<!--.*?-->', '' }
  $lines = @($text -split "\r?\n")
  $headers = @($lines | Where-Object { $_ -cmatch '^Open:' })
  if ($headers.Count -eq 0) {
    throw "PR #$Number has no 'Open:' line. Write 'Open: none' or list only genuinely out-of-scope items with an Issue reference and reason."
  }
  if ($headers.Count -ne 1) {
    throw "PR #$Number must have exactly one 'Open:' entry."
  }
  $index = [Array]::IndexOf($lines, $headers[0])
  if ($headers[0] -cmatch '^Open:[ \t]*none[ \t]*$') { return }
  if ($headers[0] -cnotmatch '^Open:[ \t]*$') {
    throw "PR #$Number must use exactly 'Open: none' or put 'Open:' on its own line before the listed items."
  }
  $items = @()
  for ($i = $index + 1; $i -lt $lines.Count; $i++) {
    if ($lines[$i] -match '^[ \t]*$') {
      continue
    }
    if ($lines[$i] -notmatch '^-[ \t]+\S') { break }
    $items += $lines[$i]
  }
  if ($items.Count -eq 0) {
    throw "PR #$Number has an empty 'Open:' list. Use 'Open: none' or add one or more '- <item> - <Issue reference>; out of scope because <reason>.' lines."
  }
  foreach ($item in $items) {
    if ($item -notmatch '(?i)(?:https?://github\.com/[^\s/]+/[^\s/]+/issues/\d+|[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#\d+|(?<![\w/])#\d+)') {
      throw "PR #$Number lists an 'Open:' item without an Issue reference: $item"
    }
    if ($item -notmatch '(?i)\bout of scope because\s+\S') {
      throw "PR #$Number lists an 'Open:' item without a reason it is out of scope: $item"
    }
  }
}

# The review mark lives in the Git directory of this work tree (Issue #723): it is never committed, needs no ignore
# rule in downstream projects, and each worktree keeps its own. Earlier versions wrote .mercury/state/review-passed.
$reviewFlag = Invoke-Utf8Native "git" @("-C", $repoRoot, "rev-parse", "--git-path", "mercury-review-passed")
if ($LASTEXITCODE -ne 0) {
  throw "Unable to locate the Git directory for the review mark."
}
$reviewFlag = "$reviewFlag".Trim()
if (-not [System.IO.Path]::IsPathRooted($reviewFlag)) {
  $reviewFlag = Join-Path $repoRoot $reviewFlag
}
# The project's integration branch is protected too, whatever its name (#723).
$protectedBranches = @(@("develop", "main", "master") + @(Get-IntegrationBranch) | Select-Object -Unique)
# So is the remote's default branch, when the clone records one: a default branch such as build/release would
# otherwise pass as a task branch now that the agent suffix is optional (#832). Keep --quiet: without it a clone
# that records no origin/HEAD writes to stderr, which stops the script under $ErrorActionPreference = Stop.
$remoteHead = Invoke-Utf8Native "git" @("-C", $repoRoot, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
if ($LASTEXITCODE -eq 0 -and "$remoteHead".Trim() -match '^origin/(.+)$') {
  $protectedBranches = @($protectedBranches + $Matches[1] | Select-Object -Unique)
}
# Accept purpose-named task branches: <type>/<purpose> (Issue #703; agent suffix optional since #832).
# The purpose comes first so people can read what the branch is for; a team or an agent may be named at the end of
# the purpose but is not required. Prefixes such
# as codex/, claude/ and lane/ are rejected, and mercury/ stays reserved for the update bot. The purpose has no
# length limit and holds no further slash.
#   - feature/TASK-703
#   - fix/guard-premerge-guard-codex      (team "guard", agent "codex": still valid)
$branchTypes = "feature|feat|fix|hotfix|docs|chore|refactor|test|perf|ci|build"
$featureTaskPattern = "^($branchTypes)/[A-Za-z0-9][A-Za-z0-9._-]*$"
# Branches created before #703 keep their names and can still be committed to; do not create new ones.
$legacyBranchPattern = "^lane/[A-Za-z0-9._-]+/(init|[0-9]+(-[A-Za-z0-9._-]+)?)$"
$branchFormHelp = "<type>/<purpose> with type in $($branchTypes.Replace('|', ', ')), e.g. feature/TASK-703 or fix/guard-premerge"

function Get-CurrentBranch {
  $branchOutput = git -C $repoRoot rev-parse --abbrev-ref HEAD
  if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($branchOutput)) {
    throw "Unable to determine the current git branch."
  }

  return $branchOutput.Trim()
}

function Get-StagedTreeHash {
  $treeOutput = git -C $repoRoot write-tree
  $tree = if ($LASTEXITCODE -eq 0 -and $treeOutput) { $treeOutput.Trim() } else { "" }
  if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($tree)) {
    throw "Unable to capture the staged tree snapshot for review verification."
  }

  return $tree
}

function Get-CurrentHead {
  $headOutput = git -C $repoRoot rev-parse HEAD
  if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($headOutput)) {
    throw "Unable to determine the current git HEAD."
  }

  return $headOutput.Trim()
}

function Test-ProtectedBranch {
  param([string]$Branch)
  return $protectedBranches -contains $Branch
}

function Assert-TaskBranch {
  param([string]$Branch)

  if (Test-ProtectedBranch -Branch $Branch) {
    throw "Protected branch '$Branch' is not allowed for Codex commits or pushes. Use $branchFormHelp."
  }

  if ($Branch -cnotmatch $featureTaskPattern -and $Branch -cnotmatch $legacyBranchPattern) {
    throw "Branch '$Branch' does not match $branchFormHelp. Move the work to such a branch before mutating git state."
  }
}

function Write-ReviewFlag {
  param([string]$Branch)

  $snapshot = [ordered]@{
    reviewedAt = [DateTime]::UtcNow.ToString("o")
    branch = $Branch
    stagedTree = Get-StagedTreeHash
  } | ConvertTo-Json -Compress
  Set-Content -LiteralPath $reviewFlag -Value $snapshot -Encoding ascii
}

function Clear-ReviewFlag {
  if (Test-Path -LiteralPath $reviewFlag) {
    Remove-Item -LiteralPath $reviewFlag -Force
  }
}

function Assert-ReviewFlag {
  if (-not (Test-Path -LiteralPath $reviewFlag)) {
    throw "Missing review flag. Inspect the staged diff and run the required checks, then run 'powershell -ExecutionPolicy Bypass -File $PSCommandPath mark-review'."
  }

  try {
    $snapshot = (Get-Content -LiteralPath $reviewFlag -Raw -Encoding UTF8 | ConvertFrom-Json)
  } catch {
    throw "Review flag is unreadable. Re-run mark-review before committing."
  }

  $currentBranch = Get-CurrentBranch
  if ($snapshot.branch -ne $currentBranch) {
    throw "Review flag was recorded on branch '$($snapshot.branch)', but current branch is '$currentBranch'. Re-run mark-review."
  }

  $currentTree = Get-StagedTreeHash
  if ($snapshot.stagedTree -ne $currentTree) {
    throw "Staged content changed after mark-review. Re-run mark-review before committing."
  }
}

function Test-ProtectedPushSpec {
  param([string]$Token)

  if ([string]::IsNullOrWhiteSpace($Token) -or $Token.StartsWith("-")) {
    return $false
  }

  # Strip leading + (force-push marker: +src:dst or +branch) before parsing
  $cleanToken = if ($Token.StartsWith("+")) { $Token.Substring(1) } else { $Token }

  $destination = $cleanToken
  if ($cleanToken.Contains(":")) {
    $destination = $cleanToken.Split(":", 2)[1]
  }

  if ([string]::IsNullOrWhiteSpace($destination)) {
    return $false
  }

  return $protectedBranches -contains ($destination -replace "^refs/heads/", "")
}

function Get-ConfiguredRemote {
  $remotes = @(git -C $repoRoot remote 2>$null)
  if ($LASTEXITCODE -ne 0 -or $remotes.Count -eq 0) {
    return @("origin", "upstream")
  }

  $normalized = @(
    $remotes |
      ForEach-Object { $_.Trim() } |
      Where-Object { -not [string]::IsNullOrWhiteSpace($_) }
  )

  $preferred = @()
  foreach ($name in @("upstream", "origin")) {
    if ($normalized -contains $name) {
      $preferred += $name
    }
  }

  foreach ($name in $normalized) {
    if ($preferred -notcontains $name) {
      $preferred += $name
    }
  }

  return $preferred
}

function Assert-SafePushTarget {
  param(
    [string]$Branch,
    [string]$CommandText
  )

  Assert-TaskBranch -Branch $Branch

  if ([string]::IsNullOrWhiteSpace($CommandText)) {
    throw "PushCommand is required for pre-push validation. Invoke push via git-safe.ps1 next to this guard or pass the full git push command text."
  }

  if ($CommandText -match '(^|\s)--all(\s|$)' -or $CommandText -match '(^|\s)--mirror(\s|$)') {
    throw "Broad or destructive push flags are forbidden in Codex guard mode."
  }

  if ($CommandText -match '(^|\s)(--force(\S*)?|--delete|-d|-f)(\s|$)') {
    throw "Destructive push flags (--force/--force-with-lease/--delete) are forbidden in Codex guard mode."
  }

  $tokens = $CommandText -split '\s+'
  $knownTokens = @("git", "push") + (Get-ConfiguredRemote)
  $refspecs = 0
  foreach ($token in $tokens) {
    if ([string]::IsNullOrWhiteSpace($token) -or $token -in $knownTokens -or $token.StartsWith("-")) {
      continue
    }
    # A leading + forces the update like --force, and a pattern can reach branches the words do not name (#772).
    if ($token.StartsWith("+")) {
      throw "Force-update refspecs (+<src>:<dst>) are forbidden in Codex guard mode: $CommandText"
    }
    if ($token.Contains("*")) {
      throw "Pattern refspecs (*) are forbidden in Codex guard mode: $CommandText"
    }
    $refspecs++
  }
  if ($refspecs -eq 0) {
    # Without a refspec the target comes from push.default and remote.<name>.push, which the words do not show.
    throw "Name what to push: git push <remote> <branch>. A push without a refspec is forbidden in Codex guard mode: $CommandText"
  }
  foreach ($token in $tokens) {
    if ($token -match '^-[^-][A-Za-z]+$') {
      $shortFlags = $token.Substring(1).ToCharArray()
      if ($shortFlags -contains 'f' -or $shortFlags -contains 'd') {
        throw "Destructive push flags (--force/--force-with-lease/--delete) are forbidden in Codex guard mode."
      }
    }

    if ($token -in $knownTokens) {
      continue
    }

    if ($token.StartsWith(":")) {
      throw "Branch deletion refspecs are forbidden in Codex guard mode: $CommandText"
    }

    if (Test-ProtectedPushSpec -Token $token) {
      throw "Push command targets a protected branch: $CommandText"
    }
  }
}

function Get-RemoteHost {
  $hosts = New-Object System.Collections.Generic.List[string]

  foreach ($remoteName in Get-ConfiguredRemote) {
    try { $remoteOutput = git -C $repoRoot remote get-url $remoteName 2>$null }
    catch [System.Management.Automation.RemoteException] { continue }
    $remote = if ($LASTEXITCODE -eq 0 -and $remoteOutput) { $remoteOutput.Trim() } else { "" }
    if ([string]::IsNullOrWhiteSpace($remote)) {
      continue
    }

    $remoteHost = $null
    try {
      $uri = [Uri]$remote
      if ($uri.IsAbsoluteUri -and -not [string]::IsNullOrWhiteSpace($uri.DnsSafeHost)) {
        $remoteHost = $uri.DnsSafeHost
      }
    } catch {
      $remoteHost = $null
    }

    if (-not $remoteHost -and $remote -match '^[^@]+@(?<host>[^:]+):.+$') {
      $remoteHost = $Matches["host"]
    }

    if (-not [string]::IsNullOrWhiteSpace($remoteHost) -and -not $hosts.Contains($remoteHost)) {
      $hosts.Add($remoteHost)
    }
  }

  if ($hosts.Count -eq 0) {
    $hosts.Add("github.com")
  }

  return @($hosts)
}

function Assert-GhCliAvailable {
  $ghCommand = Get-Command gh -ErrorAction SilentlyContinue
  if (-not $ghCommand) {
    throw "GitHub CLI (gh) is not installed or not in PATH. Install it and run 'gh auth login' before using pre-merge checks."
  }

  $candidateHosts = Get-RemoteHost
  $errors = @()
  foreach ($remoteHost in $candidateHosts) {
    try {
      $null = & gh auth status --active --hostname $remoteHost 2>$null
      if ($LASTEXITCODE -eq 0) { return }
    } catch [System.Management.Automation.RemoteException] {
      # Windows PowerShell treats native stderr as a terminating error. Try the next host.
    }

    $errors += "${remoteHost}: run 'gh auth login' for this host and retry."
  }

  throw "GitHub CLI authentication check failed for hosts [$($candidateHosts -join ', ')]. $($errors -join ' | ')"
}

function Get-RepositoryCoordinate {
  $repoJson = Invoke-Utf8Native "gh" @("repo", "view", "--json", "owner,name")
  if ($LASTEXITCODE -ne 0) {
    throw "Unable to determine the current GitHub repository via 'gh repo view --json owner,name'."
  }

  try {
    $repo = $repoJson | ConvertFrom-Json -ErrorAction Stop
  } catch {
    throw "GitHub CLI returned invalid repository metadata."
  }
  if (-not $repo) {
    throw "Unable to determine the current GitHub repository via 'gh repo view --json owner,name'."
  }
  if ([string]::IsNullOrWhiteSpace([string]$repo.owner.login) -or [string]::IsNullOrWhiteSpace([string]$repo.name)) {
    throw "GitHub CLI returned incomplete repository metadata."
  }

  return [pscustomobject]@{
    owner = $repo.owner.login
    name = $repo.name
  }
}

function Get-DefaultBranch {
  # The repository's default branch as GitHub reports it (#793). A project may integrate on one branch and keep another
  # as its default (GitHub reads workflow schedules only from the default one), so a pull request into the default
  # branch is a supported target too. Asked only when a pull request targets something else than the integration branch.
  param([string]$Repository)

  $repoJson = Invoke-Utf8Native "gh" @("repo", "view", $Repository, "--json", "defaultBranchRef")
  if ($LASTEXITCODE -ne 0 -or -not $repoJson) {
    throw "Unable to determine the default branch of $Repository via 'gh repo view --json defaultBranchRef'."
  }
  try {
    $repo = ($repoJson -join "`n") | ConvertFrom-Json -ErrorAction Stop
  } catch {
    throw "GitHub CLI returned invalid default-branch metadata."
  }
  if ($null -eq $repo -or
      -not (Test-JsonProperty -InputObject $repo -Name "defaultBranchRef") -or
      $null -eq $repo.defaultBranchRef -or
      -not (Test-JsonProperty -InputObject $repo.defaultBranchRef -Name "name") -or
      $repo.defaultBranchRef.name -isnot [string] -or
      [string]::IsNullOrWhiteSpace($repo.defaultBranchRef.name)) {
    throw "GitHub CLI returned incomplete default-branch metadata."
  }
  return $repo.defaultBranchRef.name
}

function Get-CheckLabel {
  param([object]$Check)

  $nameProp = $Check.PSObject.Properties["name"]
  if ($nameProp -and -not [string]::IsNullOrWhiteSpace([string]$nameProp.Value)) {
    return [string]$nameProp.Value
  }

  $contextProp = $Check.PSObject.Properties["context"]
  if ($contextProp -and -not [string]::IsNullOrWhiteSpace([string]$contextProp.Value)) {
    return [string]$contextProp.Value
  }

  return "unknown-check"
}

function Test-JsonProperty {
  param(
    [object]$InputObject,
    [string]$Name
  )

  return ($null -ne $InputObject -and $null -ne $InputObject.PSObject.Properties[$Name])
}

function Assert-GraphqlConnectionShape {
  param(
    [object]$Connection,
    [string]$Description,
    [int]$Number
  )

  if ($null -eq $Connection -or
      -not (Test-JsonProperty -InputObject $Connection -Name "nodes") -or
      $null -eq $Connection.nodes -or
      $Connection.nodes -isnot [array] -or
      -not (Test-JsonProperty -InputObject $Connection -Name "pageInfo") -or
      $null -eq $Connection.pageInfo -or
      -not (Test-JsonProperty -InputObject $Connection.pageInfo -Name "hasNextPage") -or
      $Connection.pageInfo.hasNextPage -isnot [bool] -or
      -not (Test-JsonProperty -InputObject $Connection.pageInfo -Name "endCursor")) {
    throw "GitHub returned incomplete $Description pagination for PR #$Number."
  }

  if ($Connection.pageInfo.hasNextPage -and
      [string]::IsNullOrWhiteSpace([string]$Connection.pageInfo.endCursor)) {
    throw "GitHub returned invalid $Description pagination for PR #$Number."
  }
}

function Assert-NativeReviewReceipt {
  param(
    [string]$Path,
    [string]$Repository,
    [int]$PullRequest,
    [string]$Head
  )

  if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
    throw "Native review receipt file does not exist or is not a file."
  }

  try {
    $receipt = Get-Content -LiteralPath $Path -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
  } catch {
    throw "Native review receipt is not valid JSON."
  }
  if ($null -eq $receipt -or $receipt -isnot [pscustomobject]) {
    throw "Native review receipt must be a JSON object."
  }

  foreach ($field in @("repository", "pull_request", "head", "verdict", "reviewer", "agent_id", "reviewed_at", "findings")) {
    if (-not $receipt.PSObject.Properties[$field]) {
      throw "Native review receipt is missing required field '$field'."
    }
  }

  if ($receipt.repository -isnot [string] -or $receipt.repository -cne $Repository) {
    throw "Native review receipt repository does not match the current repository."
  }
  if (($receipt.pull_request -isnot [int]) -and ($receipt.pull_request -isnot [long])) {
    throw "Native review receipt pull_request must be an integer."
  }
  if ([long]$receipt.pull_request -ne $PullRequest) {
    throw "Native review receipt pull_request does not match the requested PR."
  }
  $exempt = @()
  if ($receipt.head -is [string] -and $receipt.head -cne $Head) {
    $exempt = Get-ReviewExemptPaths -Commit $receipt.head
  }
  if ($receipt.head -isnot [string] -or ($receipt.head -cne $Head -and $exempt.Count -eq 0)) {
    throw "Native review receipt head does not match the current HEAD."
  }
  if ($receipt.verdict -isnot [string] -or $receipt.verdict -cne "pass") {
    throw "Native review receipt verdict must be 'pass'."
  }
  if ($receipt.reviewer -isnot [string] -or ($receipt.reviewer -cne "native-subagent" -and $receipt.reviewer -cne "paseo-agent")) {
    throw "Native review receipt reviewer must be 'native-subagent' or 'paseo-agent'."
  }
  # A paseo-agent receipt records a reviewer created in Paseo with the dispatch rules' read-only template. The guard
  # checks the record only; creating the reviewer that way is the integrating agent's duty.
  if ($receipt.agent_id -isnot [string] -or [string]::IsNullOrWhiteSpace($receipt.agent_id)) {
    throw "Native review receipt agent_id must be non-empty."
  }
  if (($receipt.reviewed_at -isnot [string] -and
      $receipt.reviewed_at -isnot [DateTime] -and
      $receipt.reviewed_at -isnot [DateTimeOffset]) -or
      [string]::IsNullOrWhiteSpace([string]$receipt.reviewed_at)) {
    throw "Native review receipt reviewed_at must be non-empty."
  }
  if ($receipt.findings -isnot [array] -or $receipt.findings.Count -ne 0) {
    throw "Native review receipt findings must be empty."
  }
  # Last, once the receipt is otherwise valid: an earlier reviewed head is accepted only under the exempt paths.
  if ($receipt.head -cne $Head) {
    Assert-ReviewExemptChanges -ReviewedHead $receipt.head -Head $Head -Exempt $exempt
  }
}

function Invoke-PreMergeGraphqlQuery {
  param(
    [string]$Query,
    [string]$Owner,
    [string]$Name,
    [object]$Number,
    [string]$After,
    [string]$Oid,
    [string]$Purpose
  )

  $graphqlArgs = @(
    "graphql",
    "-f", "query=$Query",
    "-F", "owner=$Owner",
    "-F", "name=$Name"
  )
  if ($null -ne $Number) {
    $graphqlArgs += @("-F", "number=$Number")
  }
  if (-not [string]::IsNullOrWhiteSpace($Oid)) {
    $graphqlArgs += @("-F", "oid=$Oid")
  }
  if (-not [string]::IsNullOrWhiteSpace($After)) {
    $graphqlArgs += @("-F", "after=$After")
  }

  $rawResponse = Invoke-Utf8Native "gh" (@("api") + $graphqlArgs)
  if ($LASTEXITCODE -ne 0) {
    throw "Unable to fetch $Purpose for PR #$Number."
  }
  try {
    $response = ($rawResponse -join "`n") | ConvertFrom-Json -ErrorAction Stop
  } catch {
    throw "GitHub returned invalid $Purpose data for PR #$Number."
  }
  if ($null -eq $response -or
      -not (Test-JsonProperty -InputObject $response -Name "data") -or
      $null -eq $response.data -or
      -not (Test-JsonProperty -InputObject $response.data -Name "repository") -or
      $null -eq $response.data.repository) {
    throw "GitHub returned incomplete $Purpose data for PR #$Number."
  }
  if (Test-JsonProperty -InputObject $response -Name "errors") {
    if (@($response.errors).Count -gt 0) {
      throw "GitHub reported an error while fetching $Purpose for PR #$Number."
    }
  }
  if (-not (Test-JsonProperty -InputObject $response.data.repository -Name "pullRequest") -and
      $null -ne $Number) {
    throw "GitHub returned incomplete $Purpose data for PR #$Number."
  }
  if ($null -eq $Number -and
      -not (Test-JsonProperty -InputObject $response.data.repository -Name "object")) {
    throw "GitHub returned incomplete $Purpose data for the current commit."
  }
  return $response
}

function Assert-NativeChecksReady {
  param(
    [string]$Owner,
    [string]$Name,
    [string]$Head,
    [int]$Number
  )

  $checkQuery = @'
query($owner: String!, $name: String!, $oid: GitObjectID!, $after: String) {
  repository(owner: $owner, name: $name) {
    object(oid: $oid) {
      ... on Commit {
        statusCheckRollup {
          contexts(first: 100, after: $after) {
            pageInfo { hasNextPage endCursor }
            nodes {
              __typename
              ... on CheckRun { name status conclusion }
              ... on StatusContext { context state }
            }
          }
        }
      }
    }
  }
}
'@

  $cursor = $null
  $seenCursors = @{}
  $checkCount = 0
  $failures = @()
  do {
    $response = Invoke-PreMergeGraphqlQuery -Query $checkQuery -Owner $Owner -Name $Name -Number $null -After $cursor -Oid $Head -Purpose "CI check state"
    $commit = $response.data.repository.object
    if ($null -eq $commit -or -not (Test-JsonProperty -InputObject $commit -Name "statusCheckRollup") -or
        $null -eq $commit.statusCheckRollup -or
        -not (Test-JsonProperty -InputObject $commit.statusCheckRollup -Name "contexts")) {
      throw "PR #$Number has no complete CI check rollup; native review receipt cannot replace CI."
    }

    $connection = $commit.statusCheckRollup.contexts
    Assert-GraphqlConnectionShape -Connection $connection -Description "CI check" -Number $Number
    foreach ($check in @($connection.nodes)) {
      $checkCount++
      if (-not (Test-JsonProperty -InputObject $check -Name "__typename")) {
        $failures += "unknown-check [missing check type]"
        continue
      }
      if ($check.__typename -ceq "CheckRun") {
        if (-not (Test-JsonProperty -InputObject $check -Name "status") -or
            -not (Test-JsonProperty -InputObject $check -Name "conclusion") -or
            $check.status -cne "COMPLETED" -or $check.conclusion -cne "SUCCESS") {
          $failures += "$(Get-CheckLabel -Check $check) [$($check.status)/$($check.conclusion)]"
        }
        continue
      }
      if ($check.__typename -ceq "StatusContext") {
        if (-not (Test-JsonProperty -InputObject $check -Name "state") -or $check.state -cne "SUCCESS") {
          $failures += "$(Get-CheckLabel -Check $check) [$($check.state)]"
        }
        continue
      }
      $failures += "$(Get-CheckLabel -Check $check) [unknown check type $($check.__typename)]"
    }

    if ($connection.pageInfo.hasNextPage) {
      $nextCursor = [string]$connection.pageInfo.endCursor
      if ([string]::IsNullOrWhiteSpace($nextCursor) -or $seenCursors.ContainsKey($nextCursor)) {
        throw "GitHub returned invalid CI check pagination for PR #$Number."
      }
      $seenCursors[$nextCursor] = $true
      $cursor = $nextCursor
    } else {
      $cursor = $null
    }
  } while ($cursor)

  if ($checkCount -eq 0) {
    throw "PR #$Number has no CI checks; native review receipt cannot replace CI."
  }
  if ($failures.Count -gt 0) {
    throw "PR #$Number has non-successful status checks: $($failures -join ', ')"
  }
}

function Assert-NoActiveChangesRequested {
  param(
    [string]$Owner,
    [string]$Name,
    [int]$Number
  )

  $reviewQuery = @'
query($owner: String!, $name: String!, $number: Int!, $after: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviews(first: 100, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes { state submittedAt author { login } }
      }
    }
  }
}
'@
  $reviewCursor = $null
  $seenReviewCursors = @{}
  $latestSubstantiveReviews = @{}
  do {
    $reviewResponse = Invoke-PreMergeGraphqlQuery -Query $reviewQuery -Owner $Owner -Name $Name -Number $Number -After $reviewCursor -Purpose "review state"
    $pullRequest = $reviewResponse.data.repository.pullRequest
    if ($null -eq $pullRequest -or -not (Test-JsonProperty -InputObject $pullRequest -Name "reviews")) {
      throw "GitHub returned incomplete review state for PR #$Number."
    }
    $reviewPage = $pullRequest.reviews
    Assert-GraphqlConnectionShape -Connection $reviewPage -Description "review" -Number $Number
    foreach ($review in @($reviewPage.nodes)) {
      if (-not (Test-JsonProperty -InputObject $review -Name "state")) {
        throw "GitHub returned an incomplete review node for PR #$Number."
      }
      if ($review.state -cnotin @("APPROVED", "CHANGES_REQUESTED", "DISMISSED")) {
        continue
      }
      if (-not (Test-JsonProperty -InputObject $review -Name "author") -or $null -eq $review.author -or
          -not (Test-JsonProperty -InputObject $review.author -Name "login") -or
          [string]::IsNullOrWhiteSpace([string]$review.author.login) -or
          -not (Test-JsonProperty -InputObject $review -Name "submittedAt") -or
          [string]::IsNullOrWhiteSpace([string]$review.submittedAt)) {
        throw "GitHub returned incomplete substantive review data for PR #$Number."
      }
      $reviewer = [string]$review.author.login
      $submittedAt = [DateTimeOffset]::MinValue
      if (-not [DateTimeOffset]::TryParse([string]$review.submittedAt, [ref]$submittedAt)) {
        throw "GitHub returned an invalid review timestamp for PR #$Number."
      }
      if (-not $latestSubstantiveReviews.ContainsKey($reviewer) -or
          $submittedAt -gt $latestSubstantiveReviews[$reviewer].submittedAt -or
          ($submittedAt -eq $latestSubstantiveReviews[$reviewer].submittedAt -and
            $review.state -ceq "CHANGES_REQUESTED" -and
            $latestSubstantiveReviews[$reviewer].state -cne "CHANGES_REQUESTED")) {
        $latestSubstantiveReviews[$reviewer] = [pscustomobject]@{
          state = [string]$review.state
          submittedAt = $submittedAt
        }
      }
    }
    if ($reviewPage.pageInfo.hasNextPage) {
      $nextCursor = [string]$reviewPage.pageInfo.endCursor
      if ([string]::IsNullOrWhiteSpace($nextCursor) -or $seenReviewCursors.ContainsKey($nextCursor)) {
        throw "GitHub returned invalid review pagination for PR #$Number."
      }
      $seenReviewCursors[$nextCursor] = $true
      $reviewCursor = $nextCursor
    } else {
      $reviewCursor = $null
    }
  } while ($reviewCursor)

  $changesRequestedReviewers = @(
    foreach ($reviewer in $latestSubstantiveReviews.Keys) {
      if ($latestSubstantiveReviews[$reviewer].state -ceq "CHANGES_REQUESTED") {
        $reviewer
      }
    }
  )
  if ($changesRequestedReviewers.Count -gt 0) {
    throw "PR #$Number has active CHANGES_REQUESTED review(s) from: $($changesRequestedReviewers -join ', ')."
  }
}

function Assert-PreMergeReady {
  param(
    [int]$Number,
    [string]$ExpectedBranch,
    [string]$ExpectedHead,
    [string]$ReceiptPath
  )

  if ($Number -le 0) {
    throw "PullRequestNumber must be a positive integer for pre-merge checks."
  }

  $repo = Get-RepositoryCoordinate
  $repoName = "$($repo.owner)/$($repo.name)"
  $fields = "number,state,isDraft,mergeable,reviewDecision,headRefName,headRefOid,baseRefName,body"
  if ($ReceiptPath) {
    Assert-NativeReviewReceipt -Path $ReceiptPath -Repository $repoName -PullRequest $Number -Head $ExpectedHead
  } else {
    $fields += ",statusCheckRollup"
  }
  $prJson = Invoke-Utf8Native "gh" @("pr", "view", "$Number", "--repo", $repoName, "--json", $fields)
  if ($LASTEXITCODE -ne 0 -or -not $prJson) {
    throw "Unable to fetch PR metadata for #$Number."
  }
  try {
    $pr = $prJson | ConvertFrom-Json -ErrorAction Stop
  } catch {
    throw "GitHub CLI returned invalid PR metadata for #$Number."
  }

  foreach ($field in @("number", "state", "isDraft", "mergeable", "reviewDecision", "headRefName", "headRefOid", "baseRefName")) {
    if (-not (Test-JsonProperty -InputObject $pr -Name $field)) {
      throw "GitHub returned incomplete PR metadata for #$Number."
    }
  }

  if ($pr.number -ne $Number) {
    throw "GitHub returned metadata for a different pull request."
  }

  if ($pr.headRefName -ne $ExpectedBranch) {
    throw "PR #$Number belongs to branch '$($pr.headRefName)', but current branch is '$ExpectedBranch'."
  }

  if ($pr.headRefOid -ne $ExpectedHead) {
    throw "PR #$Number is at '$($pr.headRefOid)', but current HEAD is '$ExpectedHead'. Push/fetch and retry."
  }
  $trunk = Get-IntegrationBranch
  if ($ReceiptPath -and $pr.baseRefName -cne $trunk) {
    # The only other supported target is the repository's default branch (#793), for a project that integrates on one
    # branch and releases to another. Every check below applies to such a pull request unchanged.
    $defaultBranch = Get-DefaultBranch -Repository $repoName
    if ($pr.baseRefName -cne $defaultBranch) {
      throw "PR #$Number targets '$($pr.baseRefName)'; pre-merge checks accept the integration branch '$trunk' (params.integration_branch) or the repository's default branch '$defaultBranch'."
    }
  }

  if ($pr.state -cne "OPEN") {
    throw "PR #$Number is not open."
  }
  if ($pr.isDraft -ne $false) {
    throw "PR #$Number is still a draft."
  }
  if ($pr.mergeable -cne "MERGEABLE") {
    throw "PR #$Number is not confirmed mergeable."
  }
  $body = if (Test-JsonProperty -InputObject $pr -Name "body") { [string]$pr.body } else { "" }
  Assert-OpenPullRequestBody -Number $Number -Body $body
  if (Test-PackSelected -Pack "kb") {
    Assert-KbPullRequestBody -Number $Number -Body $body
  }

  $decision = if ($null -eq $pr.reviewDecision) { "" } else { [string]$pr.reviewDecision }
  if ($decision -ceq "CHANGES_REQUESTED") {
    throw "PR #$Number has a GitHub CHANGES_REQUESTED decision."
  }
  if (-not $ReceiptPath -and $decision -cne "APPROVED") {
    throw "PR #$Number is not approved. Current reviewDecision: $decision"
  }
  if ($ReceiptPath -and $decision -cnotin @("", "APPROVED", "REVIEW_REQUIRED")) {
    throw "PR #$Number has an unsupported GitHub review decision: $decision"
  }

  if ($ReceiptPath) {
    Assert-NativeChecksReady -Owner $repo.owner -Name $repo.name -Head $ExpectedHead -Number $Number
  } else {
    $failingChecks = @()
    foreach ($check in @($pr.statusCheckRollup)) {
      $name = Get-CheckLabel -Check $check
      if ($check.__typename -eq "CheckRun") {
        if ($check.status -ne "COMPLETED" -or $check.conclusion -notin @("SUCCESS", "SKIPPED", "NEUTRAL")) {
          $failingChecks += "$name [$($check.status)/$($check.conclusion)]"
        }
        continue
      }

      if ($check.__typename -eq "StatusContext") {
        if ($check.state -ne "SUCCESS") {
          $failingChecks += "$name [$($check.state)]"
        }
      }
    }
    if ($failingChecks.Count -gt 0) {
      throw "PR #$Number has non-successful status checks: $($failingChecks -join ', ')"
    }
  }

  # Native receipt mode checks full review history by substantive state per reviewer.
  # Ordinary GitHub approval mode keeps its existing review-decision gate.
  if ($ReceiptPath) {
    Assert-NoActiveChangesRequested -Owner $repo.owner -Name $repo.name -Number $Number
  }

  $cursor = $null
  $seenThreadCursors = @{}
  $unresolvedCount = 0
  $threadQuery = @'
query($owner: String!, $name: String!, $number: Int!, $after: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(first: 100, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes { isResolved }
      }
    }
  }
}
'@

  do {
    $response = Invoke-PreMergeGraphqlQuery -Query $threadQuery -Owner $repo.owner -Name $repo.name -Number $Number -After $cursor -Purpose "review thread state"
    $threadPullRequest = $response.data.repository.pullRequest
    if ($null -eq $threadPullRequest -or -not (Test-JsonProperty -InputObject $threadPullRequest -Name "reviewThreads")) {
      throw "GitHub returned incomplete review thread state for PR #$Number."
    }
    $threadPage = $threadPullRequest.reviewThreads
    Assert-GraphqlConnectionShape -Connection $threadPage -Description "review thread" -Number $Number
    foreach ($node in @($threadPage.nodes)) {
      if (-not (Test-JsonProperty -InputObject $node -Name "isResolved") -or $node.isResolved -isnot [bool]) {
        throw "GitHub returned an incomplete review thread for PR #$Number."
      }
      if (-not $node.isResolved) {
        $unresolvedCount++
      }
    }

    if ($threadPage.pageInfo.hasNextPage) {
      $nextCursor = [string]$threadPage.pageInfo.endCursor
      if ([string]::IsNullOrWhiteSpace($nextCursor) -or $seenThreadCursors.ContainsKey($nextCursor)) {
        throw "GitHub returned invalid review thread pagination for PR #$Number."
      }
      $seenThreadCursors[$nextCursor] = $true
      $cursor = $nextCursor
    } else {
      $cursor = $null
    }
  } while ($cursor)

  # The gate trusts GitHub's isResolved field; the PR procedure limits when agents may resolve a thread and requires
  # evidence or user authorization for its exceptions (#773).
  if ($unresolvedCount -gt 0) {
    throw "PR #$Number still has $unresolvedCount unresolved review thread(s)."
  }
}

$branch = Get-CurrentBranch

switch ($Action) {
  "status" {
    $reviewState = if (Test-Path -LiteralPath $reviewFlag) { "present" } else { "missing" }
    Write-Output "branch=$branch"
    Write-Output "review_flag=$reviewState"
    exit 0
  }
  "mark-review" {
    Assert-TaskBranch -Branch $branch
    Write-ReviewFlag -Branch $branch
    Write-Output "review_flag=present"
    exit 0
  }
  "clear-review" {
    Clear-ReviewFlag
    Write-Output "review_flag=cleared"
    exit 0
  }
  "pre-stage" {
    Assert-TaskBranch -Branch $branch
    Write-Output "pre_stage=pass"
    exit 0
  }
  "pre-commit" {
    Assert-TaskBranch -Branch $branch
    Assert-ReviewFlag
    Write-Output "pre_commit=pass"
    exit 0
  }
  "pre-push" {
    Assert-SafePushTarget -Branch $branch -CommandText $PushCommand
    Write-Output "pre_push=pass"
    exit 0
  }
  "pre-merge" {
    Assert-GhCliAvailable
    $head = Get-CurrentHead
    if ($nativeReceiptSpecified) {
      $NativeReviewReceipt = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($NativeReviewReceipt)
    }
    Push-Location $repoRoot
    try {
      Assert-PreMergeReady -Number $PullRequestNumber -ExpectedBranch $branch -ExpectedHead $head -ReceiptPath $NativeReviewReceipt
    } finally {
      Pop-Location
    }
    if ($nativeReceiptSpecified) {
      Write-Output "native_review_receipt=validated"
    }
    Write-Output "pre_merge=pass"
    exit 0
  }
}
