# Golden Hour

One AI service for the five banks of Byte City. It reads customers' messages, follows stolen money from bank to bank, freezes it under the right bank's rule, and explains every step.

- **Backend and front end:** one FastAPI application (`backend/`) that also serves the two panels (`frontend/`, plain JavaScript, no build step).
- **Records:** Postgres when deployed, SQLite on a laptop.
- **LLM:** Groq first, Gemini as the backup; scans are read by Tesseract when it is installed, with plain-code answers when neither is available.
- **AI tools used to build it:** Claude.

See `docs/ARCHITECTURE.md` for the design, the options we rejected and the limits.

## Run it on Windows (PowerShell)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:CITY_URL = "http://localhost:12027"
$env:CITY_KEY = "the key from the dashboard"
$env:GROQ_API_KEY = "..."
$env:GEMINI_API_KEY = "..."
$env:ADMIN_PASSWORD = "choose-one"
$env:SESSION_SECRET = "any long text"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

In the Test Runner's dashboard, register `http://host.docker.internal:8000/events`, press "Check connection", and start a problem. Open `http://localhost:8000` and sign in as `admin@goldenhour.example`.

Scans need Tesseract. The Docker image has it. On a laptop, run `winget install --id UB-Mannheim.TesseractOCR` and restart the backend; without it, scans go to a Groq vision model, then to Gemini. `/health` shows which reader is in use.

Check the LLM keys with `.\.venv\Scripts\python.exe -m scripts.check_llm`. It tries every model once with a Bangla message and an invented scan.

## Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

## Deploy on Render

1. New, Blueprint, choose this repository. `render.yaml` creates the web service and the database.
2. Fill in `CITY_URL`, `CITY_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY` and `ADMIN_PASSWORD`.
3. Event API URL: `https://<service>.onrender.com/events`. Front end: `https://<service>.onrender.com`.

**Stop and restart:** in Render, open the service, then "Manual Deploy" and "Restart service". On start the backend loads its cases from the database, asks the city for the events it missed, and goes on.

## Test the live deployment with a Test Runner on a laptop

On Render, `localhost` is Render's own machine, so the live backend can't reach a Test Runner on a laptop. A temporary Cloudflare tunnel gives the Test Runner a public address. It needs no account.

```powershell
winget install --id Cloudflare.cloudflared
cloudflared tunnel --protocol http2 --url http://localhost:12027
```

1. Copy the `https://....trycloudflare.com` address it prints. On Render, set `CITY_URL` to it and `CITY_KEY` to this Test Runner's key, then save and deploy.
2. In the dashboard, register `https://<service>.onrender.com/events`, press "Check connection", and start a problem.
3. Afterwards press Ctrl+C. While the tunnel is open, anyone with the address can reach the dashboard. A new tunnel gets a new address.

`/health` shows `"city":"connected"` when the address and the key are right. "Check connection" refreshes it.

For the evaluation, set both values to the Evaluator's.

## Folders

| Folder | What it does |
|---|---|
| `backend/app/city` | Talks to the Byte City API: rate limit, retries, lookups |
| `backend/app/rules` | Which bank document allows a freeze, and rule changes during a run |
| `backend/app/fraud` | Follows the money and scores accounts, with no LLM |
| `backend/app/llm` | Reads messages and files, answers questions |
| `backend/app/engine` | Runs, events and the four kinds of case |
| `backend/app/portal` | Sign-in, what each bank may see, and the panels' API |
| `backend/data` | The bank documents as text, and the freeze rules taken from them |
| `frontend` | Admin panel and bank portal |
