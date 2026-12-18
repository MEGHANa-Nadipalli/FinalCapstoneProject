$env:PYTHONPATH = (Get-Location).Path
Write-Host "Starting FastAPI backend on http://127.0.0.1:8000 ..."
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$((Get-Location).Path)'; `$env:PYTHONPATH = '$((Get-Location).Path)'; uv run uvicorn src.api.main:app --host 127.0.0.1 --port 8000"
Start-Sleep -Seconds 3
Write-Host "Starting Streamlit unified platform..."
uv run streamlit run app\streamlit_app.py
