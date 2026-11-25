# TESPH-DSS synthetic demo on Windows

Obtain the scenario and QA inputs from a client-authorized private location. The demo combines historical sales with a simulated April–September 2026 gap. The September forecast is demonstration evidence.

## 1. Prepare the checkout

Use a Git checkout of the team's private repository on `tesph-sab`. The application was validated at commit `6e1dc5c328fe91f7c65806ee726b92101bfb9096`. The setup guide was added after that commit. Run the commands from the repository root, where `requirements.txt` and `qa` are located.

```powershell
git merge-base --is-ancestor 6e1dc5c328fe91f7c65806ee726b92101bfb9096 HEAD
if ($LASTEXITCODE -ne 0) { throw 'Use the tesph-sab checkout containing the validated application commit.' }
git lfs pull
```

If your successful run came from GitHub's **Download ZIP**, obtain a Git checkout in a separate folder. The launcher uses the Git index to verify protected input files. Git and Git LFS must be installed, and your account must have access to the private repository.

```powershell
git clone --branch tesph-sab https://github.com/Charcoal25/Streamlit-Community-Cloud.git TESPH-DSS-demo
Set-Location TESPH-DSS-demo
git lfs pull
```

Reuse the Python environment that already runs the app. Run `python --version` and `python -c "import streamlit, pandas, openpyxl"` from that environment. The demo was verified with Python 3.13.3. If you need a separate environment, run these commands from the checkout and use its interpreter for the demo.

```powershell
py -3.13 -m venv .venv-synthetic
& .\.venv-synthetic\Scripts\python.exe -m pip install -r requirements.txt
```

## 2. Place the approved inputs

Paths below are relative to the checkout. If an approved archive is supplied, its top-level `.artifacts` directory belongs directly under the repository root. Preserve the directory names and file contents. The launcher verifies the baseline files by SHA-256.

If you receive the approved inputs in a ZIP and the target files are absent, run this from the repository root. Paste the full path to your approved ZIP when prompted.

```powershell
$approvedZip = (Read-Host 'Path to the approved synthetic demo ZIP').Trim('"')
Expand-Archive -LiteralPath $approvedZip -DestinationPath (Get-Location).Path
```

| Directory | Required files |
| --- | --- |
| `.artifacts/ta_stock_scenarios/6cae56d5-040f-4547-bf5f-96cb9d2b72f9/` | `scenario_manifest.json`, `synthetic_transactions.csv`, `stock_reconciliation.csv` |
| `.artifacts/supabase_qa/37589497-2e8b-43b1-9ab1-a10e43520f7c/` | `local_manifest.json`, `tesph_qa_source.csv`, `tesph_qa_actual.csv`, `tesph_qa_mapping.csv`, `tesph_qa_stock.csv`, `tesph_qa_forecast.csv`, `tesph_qa_eligibility.csv`, `tesph_qa_decisions.csv`, `tesph_qa_refunds.csv` |

The checkout also supplies the protected historical inputs. The launcher fingerprints the full set, including inputs stored in Git LFS. Keep those tracked inputs in place. If verification fails, compare the checkout revision and hydrated LFS files to the authorized baseline.

The QA CSVs are checked for integrity. The launcher rebuilds the demo from the saved event and stock files plus the tracked historical inputs. Keep the QA CSVs separate from any database import. `tesph_qa_manifest.csv`, existing databases, login JSON, screenshots, and saved forecast/risk/restock CSVs are outside the minimum set. The separate September 3–9 synthetic holdout chart requires the additional authorized `synthetic_holdout.csv` in the scenario directory. The requested September 10–16 forecasts and decisions do not require that chart file.

The QA CSVs use pseudonymized identifiers, and the reconciliation file contains product-level inventory information. Use only a private channel approved for these files.

## 3. Start the isolated demo

Run this block in one PowerShell window. Pick a fresh, separate password for this local demo account. The password prompt hides what you type. If port 8509 is occupied, change `$demoPort` before running.

```powershell
$demoPython = (Get-Command python -ErrorAction Stop).Source
# If using the optional environment, use this line instead:
# $demoPython = (Resolve-Path .\.venv-synthetic\Scripts\python.exe).Path

$demoScenario = '6cae56d5-040f-4547-bf5f-96cb9d2b72f9'
$demoRun = "aizel-synthetic-$((Get-Date).ToString('yyyyMMdd'))-$([Guid]::NewGuid().ToString('N').Substring(0,8))"
$demoPort = 8509
$env:TESPH_AUTH_USERNAME = 'aizel-demo-local'
$demoPassword = Read-Host 'Choose a separate local demo password' -AsSecureString
$env:TESPH_AUTH_PASSWORD = [pscredential]::new($env:TESPH_AUTH_USERNAME, $demoPassword).GetNetworkCredential().Password

try {
    & $demoPython -m qa.launch_streamlit_review synthetic --scenario $demoScenario --run $demoRun --port $demoPort --warm-only
    if ($LASTEXITCODE -ne 0) { throw 'Demo preparation failed. Check the first error before restarting.' }
    & $demoPython -m qa.launch_streamlit_review synthetic --scenario $demoScenario --run $demoRun --port $demoPort
} finally {
    Remove-Item Env:\TESPH_AUTH_PASSWORD -ErrorAction SilentlyContinue
}
```

Initial preparation can take several minutes. It creates local transaction, stock, and decision storage under `.artifacts/frontend_qa/<run>/synthetic/`. Open [http://127.0.0.1:8509](http://127.0.0.1:8509) after Streamlit reports its URL, then log in as `aizel-demo-local` with the password you entered. Reuse the same run label and username if you want to reopen its saved decision cache.

## 4. Check the demonstration

| Page | Expected result |
| --- | --- |
| Dashboard → **Show simulated gap** | 218 sales lines, 488 units |
| Sales Forecast → **Generate Forecast** | September 10–16, 2026. 482 eligible products and 3,374 daily rows. Approximately 0.413343 units in the backend forecast. |
| Inventory Risk | 481 No Forecast Demand, 1 Low |
| Restock Recommendations | 0 positive recommendations |

The forecast display may round fractional predictions. The quoted total comes from the sum of the saved daily values. If `--warm-only` fails during the initial restore, keep the old files for troubleshooting and use a fresh run label on the next attempt.

The stock-scenario generator and the QA-export builder each create a fresh run ID. The QA-export builder also creates a new pseudonymization key, so recreating its CSVs cannot replace the checksummed baseline. Use the saved files and the launcher for an exact restore.
