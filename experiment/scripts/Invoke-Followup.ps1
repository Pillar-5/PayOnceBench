param([Parameter(Mandatory=$true)][string]$ApprovedPlanSha256,[string]$ResumeDirectory='')
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
$actual=(Get-FileHash -LiteralPath (Join-Path $projectRoot 'transaction-plan.json') -Algorithm SHA256).Hash.ToLower()
if($actual -cne $ApprovedPlanSha256){throw 'Exact plan hash approval did not match. Nothing sent.'}
$plan=Get-Content -Raw -LiteralPath (Join-Path $projectRoot 'transaction-plan.json') | ConvertFrom-Json
if([DateTimeOffset]::UtcNow -gt [DateTimeOffset]$plan.expiresUtc){throw 'Plan expired. Nothing sent.'}
if($plan.primaryRpc -ne 'https://rpc.sepolia.ethpandaops.io'){throw 'Unreviewed public RPC'}
$secretFile=Join-Path (Split-Path -Parent $projectRoot) 'payoncebench/secrets/wallet.dpapi'
$key=$null;$payload=$null
try{
 $secure=(Get-Content -Raw -LiteralPath $secretFile).Trim() | ConvertTo-SecureString
 $b=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
 try{$key=[Runtime.InteropServices.Marshal]::PtrToStringBSTR($b)}finally{[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b);$secure.Dispose()}
 $payload=@{key=$key;rpc=$plan.primaryRpc;approvedPlanSha256=$actual;resumeDirectory=$ResumeDirectory} | ConvertTo-Json -Compress
 $start=[Diagnostics.ProcessStartInfo]::new();$start.FileName=(Get-Command node.exe).Source;$start.Arguments='src/run-live.mjs';$start.WorkingDirectory=$projectRoot;$start.UseShellExecute=$false;$start.CreateNoWindow=$true;$start.RedirectStandardInput=$true
 $child=[Diagnostics.Process]::new();$child.StartInfo=$start;[void]$child.Start();$child.StandardInput.WriteLine($payload);$child.StandardInput.Close();$key=$null;$payload=$null;$child.WaitForExit()
 if($child.ExitCode -ne 0){throw 'Follow-up stopped. Reconcile preserved real hashes before resuming.'}
}finally{$key=$null;$payload=$null;if($child){$child.Dispose()}}
