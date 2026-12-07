<#
 Signal Trader AUDIT (READ-ONLY).
 - Tidak mengirim order, tidak mengubah file/DB, tidak mencetak secret (semua output di-redact).
 - Jalankan dari mana saja:
     powershell -ExecutionPolicy Bypass -File .\audit_signal_trader.ps1 -Repo D:\raipi\Trading-Signal
   Opsional (lebih lama): -RunParity  -RunFrontend  -RunTests
 - Hasil: <Repo>\audit_out\audit_<waktu>.txt  -> kirim file itu ke Claude.
#>
param(
  [string]$Repo = 'D:\raipi\Trading-Signal',
  [string]$Api  = 'http://127.0.0.1:8000',
  [switch]$RunParity, [switch]$RunFrontend, [switch]$RunTests
)
$ErrorActionPreference = 'Continue'
if (-not (Test-Path $Repo)) { Write-Host "Repo tidak ditemukan: $Repo"; exit 1 }
Set-Location $Repo
$ts = Get-Date -Format 'yyyyMMdd_HHmmss'
$outDir = Join-Path $Repo 'audit_out'
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$report = Join-Path $outDir "audit_$ts.txt"
$script:buf = New-Object System.Collections.Generic.List[string]

function Redact([string]$s) {
  if ($null -eq $s) { return '' }
  $s = [regex]::Replace($s, '\d{6,}:[A-Za-z0-9_\-]{20,}', '<TG_TOKEN>')
  $s = [regex]::Replace($s, '(?i)(password|passwd|pwd|api[_-]?key|secret|token|authorization|bearer)(["''\s:=]+)([^\s"'',}\]]{3,})', '$1$2<REDACTED>')
  $s = [regex]::Replace($s, 'sk-[A-Za-z0-9_\-]{16,}', '<KEY>')
  $s = [regex]::Replace($s, '[A-Za-z0-9+_\-]{40,}', '<LONG>')
  return $s
}
function RedactCode([string]$s) {   # untuk baris kode: jangan rusak kata kunci
  if ($null -eq $s) { return '' }
  $s = [regex]::Replace($s, '\d{6,}:[A-Za-z0-9_\-]{20,}', '<TG_TOKEN>')
  $s = [regex]::Replace($s, 'sk-[A-Za-z0-9_\-]{16,}', '<KEY>')
  $s = [regex]::Replace($s, '["''][A-Za-z0-9+_\-]{40,}["'']', '"<LONG>"')
  return $s
}
function W([string]$s) { $script:buf.Add($s); Write-Host $s }
function H([string]$s) { W ''; W ('=' * 70); W "## $s"; W ('=' * 70) }
function Step([string]$name, [scriptblock]$sb) { H $name; try { & $sb } catch { W ('ERROR: ' + (Redact $_.Exception.Message)) } }
function Call([string]$path, [int]$t = 15) { Invoke-RestMethod ($Api + $path) -TimeoutSec $t }
function J($o, [int]$max = 2500) {
  $t = Redact (($o | ConvertTo-Json -Depth 6 -Compress))
  if ($t.Length -gt $max) { $t = $t.Substring(0, $max) + '...(dipotong)' }
  W $t
}
$ex = '\\(\.venv|venv|node_modules|\.next|\.git|__pycache__|dist|target|audit_out|\.pytest_cache)\\'
$all = @(Get-ChildItem $Repo -Recurse -File -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notmatch $ex })
function Rel($f) { $p = if ($f -is [string]) { $f } else { $f.FullName }; $p.Substring($Repo.Length).TrimStart('\') }
function Sel([string]$like) { @($all | Where-Object { (Rel $_) -like $like }) }
function Grep([string]$label, $files, [string]$pattern, [int]$ctx = 0, [int]$max = 40) {
  W "[$label] pola: $pattern"
  $n = 0; $total = 0
  foreach ($f in $files) {
    $lines = @(Get-Content $f.FullName -ErrorAction SilentlyContinue)
    for ($i = 0; $i -lt $lines.Count; $i++) {
      if ($lines[$i] -match $pattern) {
        $total++
        if ($n -lt $max) {
          $s = [Math]::Max(0, $i - $ctx); $e = [Math]::Min($lines.Count - 1, $i + $ctx)
          for ($k = $s; $k -le $e; $k++) {
            $mark = if ($k -eq $i) { '>' } else { ' ' }
            $t = $lines[$k].Trim(); if ($t.Length -gt 170) { $t = $t.Substring(0, 170) }
            W ('  {0} {1}:{2}: {3}' -f $mark, (Rel $f), ($k + 1), (RedactCode $t))
          }
          $n++
        }
      }
    }
  }
  if ($total -eq 0) { W '  (tidak ada kecocokan)' } elseif ($total -gt $max) { W "  (+$($total - $max) kecocokan lain)" }
}

$py = Join-Path $Repo 'backend\.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { $py = 'python' }

W "Signal Trader audit  $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  repo=$Repo"

Step '0. LINGKUNGAN' {
  W ('python   : ' + ((& $py --version 2>&1) -join ' '))
  W ('node     : ' + ((& node --version 2>&1) -join ' '))
  $pk = & $py -m pip list 2>$null | Select-String -Pattern '^(MetaTrader5|fastapi|uvicorn|pandas|numpy|pydantic|httpx|aiogram|python-telegram-bot|SQLAlchemy|pytest|mplfinance|matplotlib)\s'
  $pk | ForEach-Object { W ('  pkg ' + $_.Line) }
  W ('git repo : ' + (Test-Path (Join-Path $Repo '.git')))
  if (Test-Path (Join-Path $Repo '.git')) {
    W ('git HEAD : ' + ((git log -1 --format='%h %ad %s' --date=short 2>&1) -join ' '))
    W ('git dirty: ' + @(git status --short 2>$null).Count + ' file berubah')
    W 'file sensitif yang TERLACAK git (harus kosong):'
    git ls-files | Where-Object { $_ -match 'telegram\.json|mt5_accounts|llm\.yaml|\.env|\.db$|\.parquet$' } | ForEach-Object { W "  TRACKED: $_" }
  }
  W 'proses & port:'
  Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue | ForEach-Object { W ("  port 8000 state=$($_.State) pid=$($_.OwningProcess)") }
  Get-Process -Name 'python*', 'terminal64', 'node' -ErrorAction SilentlyContinue | ForEach-Object { W ("  proc $($_.Name) pid=$($_.Id)") }
}

Step '1. STRUKTUR REPO' {
  Get-ChildItem $Repo -Directory | Where-Object { $_.FullName -notmatch $ex } | ForEach-Object {
    $d = $_.FullName
    $fs = @($all | Where-Object { $_.FullName.StartsWith($d + '\') })
    $loc = 0; $fs | Where-Object { $_.Extension -in '.py', '.ts', '.tsx' } | ForEach-Object { $loc += @(Get-Content $_.FullName -ErrorAction SilentlyContinue).Count }
    W ('  {0,-18} files={1,-5} LOC(py/ts)={2}' -f $_.Name, $fs.Count, $loc)
  }
  W 'modul backend (LOC terbesar):'
  Sel 'backend\app\*.py' | ForEach-Object { [pscustomobject]@{ F = (Rel $_); L = @(Get-Content $_.FullName).Count } } |
    Sort-Object L -Descending | Select-Object -First 30 | ForEach-Object { W ('  {0,5}  {1}' -f $_.L, $_.F) }
  W '.gitignore (non-komentar):'
  if (Test-Path .gitignore) { Get-Content .gitignore | Where-Object { $_ -and $_ -notmatch '^\s*#' } | ForEach-Object { W "  $_" } } else { W '  (TIDAK ADA .gitignore)' }
}

Step '2. API: DAFTAR ENDPOINT' {
  $o = Call '/openapi.json' 20
  foreach ($p in $o.paths.PSObject.Properties) { W ('  {0}  [{1}]' -f $p.Name, (($p.Value.PSObject.Properties.Name | ForEach-Object { $_.ToUpper() }) -join ',')) }
}

Step '3. API: HEALTH, CONFIG (REDACTED), FLAGS, PROFIL' {
  W 'health:'; J (Call '/api/v1/health' 10)
  $c = Call '/api/v1/config' 10
  $m = $c.mt5
  $lg = [string]$m.login; if ($lg.Length -gt 3) { $lg = ('*' * ($lg.Length - 3)) + $lg.Substring($lg.Length - 3) }
  W ("mt5: server=$($m.server) login=$lg mode=$($m.mode) symbol=$($m.symbol) terminal_path=$($m.terminal_path)")
  $json = $c | ConvertTo-Json -Depth 8
  foreach ($mm in [regex]::Matches($json, '"([A-Za-z_]*(password|token|api_key|secret)[A-Za-z_]*)"\s*:\s*"([^"]*)"', 'IgnoreCase')) {
    $v = $mm.Groups[3].Value
    $st = if ($v -match 'REDACTED|^\*+$|^$') { 'OK (redacted/kosong)' } else { 'BOCOR - nilai terlihat di /config!' }
    W ("  config key $($mm.Groups[1].Value): $st")
  }
  W 'feature-flags:'; J (Call '/api/v1/feature-flags' 10)
  W 'profiles:'; J (Call '/api/v1/profiles' 10)
}

Step '4. MT5: TICK BERGERAK? + SNAPSHOT v1' {
  $a = Call '/api/v1/mt5/symbol' 10; Start-Sleep 5; $b = Call '/api/v1/mt5/symbol' 10
  W ("a: bid=$($a.bid) ask=$($a.ask) tick=$($a.tick_time)")
  W ("b: bid=$($b.bid) ask=$($b.ask) tick=$($b.tick_time)")
  $mv = ($a.bid -ne $b.bid) -or ($a.ask -ne $b.ask) -or ($a.tick_time -ne $b.tick_time)
  W ('tick bergerak: ' + $mv + '  (False bisa wajar bila pasar tutup / sepi)')
  W ('spread saat ini: ' + [math]::Round(([double]$b.ask - [double]$b.bid), 3))
  W 'snapshot v1:'; J (Call '/api/v1/strategy/v1/snapshot' 25) 3000
}

Step '5. NEWS' {
  W 'upcoming (XAUUSD, impact high):'; J (Call '/api/v1/news/upcoming?limit=8&xauusd_only=true&impact=high' 60) 3000
  W 'decision:'; J (Call '/api/v1/news/decision' 30) 2000
}

Step '6. JURNAL / DB (read-only)' {
  $dbs = @(Get-ChildItem (Join-Path $Repo 'data') -Filter *.db -ErrorAction SilentlyContinue | Select-Object -First 3)
  if ($dbs.Count -eq 0) { W 'tidak ada *.db di data\' }
  $tmp = Join-Path $env:TEMP "st_audit_$ts.py"
  @'
import sqlite3, sys, pathlib
p = pathlib.Path(sys.argv[1]).resolve()
con = sqlite3.connect(p.as_uri() + "?mode=ro", uri=True); con.row_factory = sqlite3.Row
def q(sql):
    try: return con.execute(sql).fetchall()
    except Exception as e: print("  SQLERR", str(e)[:120]); return []
tabs = [r[0] for r in q("select name from sqlite_master where type='table' and name not like 'sqlite_%'")]
cols = {t: [r[1] for r in q("pragma table_info(%s)" % t)] for t in tabs}
for t in tabs:
    n = q("select count(*) from %s" % t)[0][0]
    print("TABLE", t, "rows=%s" % n); print("  cols:", ",".join(cols[t]))
if "signals" in cols:
    s = cols["signals"]
    g = [c for c in ("strategy", "status", "mode") if c in s]
    if g:
        for r in q("select %s,count(*) n from signals group by %s" % (",".join(g), ",".join(g))): print("SIGNAL_GROUP", dict(r))
    keep = [c for c in ("id","strategy","status","mode","symbol","direction","side","entry","sl","tp1","ts_utc","created_at") if c in s]
    for r in q("select %s from signals order by 1 desc limit 15" % ",".join(keep)): print("SIGNAL", dict(r))
if "journal_trades" in cols:
    j = cols["journal_trades"]
    g = [c for c in ("strategy", "label") if c in j]
    agg = "count(*) n" + (",count(distinct ticket) uniq_ticket" if "ticket" in j else "") + (",round(sum(pnl),2) pnl" if "pnl" in j else "")
    if g:
        for r in q("select %s,%s from journal_trades group by %s" % (",".join(g), agg, ",".join(g))): print("TRADE_GROUP", dict(r))
    if "ticket" in j:
        for r in q("select ticket,count(*) n from journal_trades where ticket is not null group by ticket having n>1 limit 10"): print("DUP_TICKET", dict(r))
    txt = [c for c in ("strategy","label","notes","source_ticket") if c in j]
    if txt:
        expr = " || ' ' || ".join("coalesce(%s,'')" % c for c in txt)
        w = " or ".join("lower(%s) like '%%%s%%'" % (expr, k) for k in ("test","synthetic","fake","mock","dummy"))
        print("SYNTHETIC_ROWS", q("select count(*) from journal_trades where %s" % w)[0][0])
    if "closed_at_utc" in j:
        print("RANGE", dict(q("select min(closed_at_utc) a, max(closed_at_utc) b from journal_trades")[0]))
    if "sl" in j: print("NO_SL", q("select count(*) from journal_trades where sl is null or sl=0")[0][0])
    keep = [c for c in ("id","ticket","symbol","pnl","r_multiple","strategy","label","source_ticket","closed_at_utc") if c in j]
    for r in q("select %s from journal_trades order by 1 desc limit 8" % ",".join(keep)): print("TRADE", dict(r))
'@ | Set-Content $tmp -Encoding UTF8
  foreach ($d in $dbs) {
    W ("DB: $(Rel $d)  size=$([math]::Round($d.Length/1KB))KB  modified=$($d.LastWriteTime)")
    & $py $tmp $d.FullName 2>&1 | ForEach-Object { W ('  ' + (Redact ([string]$_))) }
  }
  Remove-Item $tmp -ErrorAction SilentlyContinue
}

Step '7. SCAN SECRET (hanya lokasi, tanpa isi)' {
  $codeExt = '.py', '.ts', '.tsx', '.js'
  $txtExt  = '.json', '.yaml', '.yml', '.env', '.txt', '.log', '.md', '.cfg', '.toml', '.ini', '.ps1'
  $ign = @(); if (Test-Path .gitignore) { $ign = @(Get-Content .gitignore | Where-Object { $_ -and $_ -notmatch '^\s*#' }) }
  function IsIgn($rel) { foreach ($g in $ign) { $gg = $g.Trim().TrimEnd('/').Replace('/', '\'); if ($gg -and ($rel -like "*$gg*")) { return $true } }; return $false }
  $code = @{ TG_TOKEN = '\d{6,}:[A-Za-z0-9_\-]{30,}'; SK_KEY = 'sk-[A-Za-z0-9_\-]{16,}'
             PASSWORD_LITERAL = '(?i)password["'']?\s*[:=]\s*["''][^"'']{6,}["'']'; API_KEY_LITERAL = '(?i)api[_-]?key["'']?\s*[:=]\s*["''][A-Za-z0-9_\-]{12,}["'']' }
  $txt  = @{ TG_TOKEN = '\d{6,}:[A-Za-z0-9_\-]{30,}'; SK_KEY = 'sk-[A-Za-z0-9_\-]{16,}'
             PASSWORD = '(?i)password["'']?\s*[:=]\s*["'']?[^\s"'',}*]{4,}'; API_KEY = '(?i)api[_-]?key["'']?\s*[:=]\s*["'']?[A-Za-z0-9_\-]{12,}' }
  $hits = 0
  foreach ($f in $all) {
    if ($f.Length -gt 2MB) { continue }
    $set = if ($codeExt -contains $f.Extension) { $code } elseif ($txtExt -contains $f.Extension -or $f.Name -like '.env*') { $txt } else { $null }
    if (-not $set) { continue }
    $lines = @(Get-Content $f.FullName -ErrorAction SilentlyContinue)
    for ($i = 0; $i -lt $lines.Count; $i++) {
      foreach ($k in $set.Keys) {
        if ($lines[$i] -match $set[$k]) {
          $hits++
          if ($hits -le 80) { $r = Rel $f; W ('  {0}:{1}  [{2}]  {3}' -f $r, ($i + 1), $k, $(if (IsIgn $r) { '(cocok pola .gitignore)' } else { '(TIDAK di .gitignore!)' })) }
        }
      }
    }
  }
  W ("total kecocokan: $hits  (ekspektasi: hanya file lokal yang di-gitignore; selain itu = perlu dicek)")
}

Step '8. ANALISIS STATIS (kode, untuk dibaca Claude)' {
  $app = Sel 'backend\app\*.py'
  W '--- gate demo/dry_run di routes ---'
  Grep 'DRYRUN' (Sel 'backend\app\api\*.py') 'dry_run|confirm' 3 40
  W '--- semua titik pengiriman order ---'
  Grep 'ORDER_SEND' $app 'order_send|order_check|\.buy\(|\.sell\(' 4 30
  W '--- guard akun demo ---'
  Grep 'DEMO_GUARD' $app 'trade_mode|TRADE_MODE_DEMO|is_demo|demo_only|demo' 0 25
  W '--- kausalitas / lookahead di strategi ---'
  Grep 'LOOKAHEAD' (Sel 'backend\app\strategies\*.py') 'ffill|bfill|center\s*=\s*True|qcut|\.rank\(|iloc\[-1\]|\.tail\(1\)|resample\(|shift\(' 0 60
  Grep 'CLOSED_BAR' (Sel 'backend\app\*.py') 'is_closed|closed_only|bar_close|forming|drop_last|\[:-1\]|iloc\[:-1\]' 0 30
  W '--- risk manager ---'
  Grep 'RISK' (Sel 'backend\app\services\risk*.py') 'volume_min|min_lot|effective_risk|risk_pct|daily_loss|weekly_loss|max_open|spread' 0 50
  W '--- kill switch ---'
  Grep 'KILL' $app 'kill_switch|killswitch' 0 30
  W '--- otorisasi Telegram ---'
  Grep 'TG_AUTH' (Sel 'backend\app\services\telegram*.py') 'whitelist|allowed|authori[sz]|chat_id|from_user|user_id' 0 40
  W '--- LLM: saklar, timeout, fallback ---'
  Grep 'LLM' $app 'llm_enabled|circuit|fallback|timeout|read_only|readonly' 0 40
  W '--- logging yang berpotensi memuat rahasia ---'
  Grep 'LOGSECRET' $app '(logger|logging|log)\.\w+\(.*(password|token|api_key|secret)' 0 20
  W '--- logika risiko/lot di frontend (seharusnya tidak ada) ---'
  Grep 'FE_LOGIC' (Sel 'apps\windows\src\*') 'lot_?size|calc(ulate)?Lot|risk_?pct|position_?size|riskPercent' 0 20
}

Step '9. PARITY (hasil tersimpan)' {
  Get-ChildItem (Join-Path $Repo 'docs') -Filter 'parity_*.txt' -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 2 | ForEach-Object {
    W ("file: $($_.Name)  modified=$($_.LastWriteTime)")
    Get-Content $_.FullName -Tail 25 | ForEach-Object { W ('  ' + (Redact $_)) }
  }
}

if ($RunParity) { Step '10. PARITY (jalan sekarang, jendela kecil)' {
  & $py -u scripts/full_parity_and_sim.py 2026-01-01 2026-03-01 2>&1 | Select-Object -Last 40 | ForEach-Object { W ('  ' + (Redact ([string]$_))) } } }
if ($RunTests) { Step '11. PYTEST' {
  & $py -m pytest -q 2>&1 | Select-Object -Last 40 | ForEach-Object { W ('  ' + (Redact ([string]$_))) } } }
if ($RunFrontend) { Step '12. FRONTEND typecheck' {
  Push-Location (Join-Path $Repo 'apps\windows'); npx tsc --noEmit 2>&1 | Select-Object -Last 30 | ForEach-Object { W ('  ' + (Redact ([string]$_))) }; Pop-Location } }

H 'SELESAI'
[System.IO.File]::WriteAllLines($report, $script:buf, (New-Object System.Text.UTF8Encoding($false)))
Write-Host ''
Write-Host "Laporan: $report  ($([math]::Round((Get-Item $report).Length/1KB)) KB)" -ForegroundColor Green
Write-Host 'Sudah di-redact otomatis. Tetap cek sekilas sebelum dikirim.'
