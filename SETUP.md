# AI Email Auto-Reply Agent — Setup Guide

## Prerequisites
- Python 3.9+
- A Google Cloud project with the Gmail API enabled
- A Gemini API key (Google AI Studio)

---

## Step 1 — Install dependencies

```bash
pip install -r requirements.txt
```

---

## Step 2 — Get Google Cloud OAuth2 credentials

1. Go to https://console.cloud.google.com/
2. Create a new project (or select an existing one).
3. Enable the **Gmail API**: APIs & Services → Library → search "Gmail API" → Enable.
4. Create OAuth2 credentials:
   - APIs & Services → Credentials → Create Credentials → **OAuth client ID**
   - Application type: **Desktop app**
   - Download the JSON file and rename it to `credentials.json`
   - Place `credentials.json` in the same folder as `email_agent.py`

> **First run only:** A browser window will open asking you to log in and grant Gmail permissions. After you approve, a `token.json` file is auto-created for subsequent runs.

---

## Step 3 — Get your Gemini API key

1. Go to https://aistudio.google.com/app/apikey
2. Click **Create API key**.
3. Set it as an environment variable:

```bash
# Linux / macOS
export GEMINI_API_KEY="your_key_here"

# Windows (PowerShell)
$env:GEMINI_API_KEY="your_key_here"
```

Or edit the `GEMINI_API_KEY` line directly in `email_agent.py`.

---

## Step 4 — Run the agent

```bash
python email_agent.py
```

The agent will:
- Authenticate with Gmail (browser popup on first run)
- Poll your inbox every 60 seconds
- Apply rule-based filters (sender/subject/header patterns)
- Send remaining emails to Gemini for classification
- Auto-reply only to emails Gemini identifies as genuine human messages
- Log everything to `email_agent.log`

---

## Configuration options (top of `email_agent.py`)

| Variable | Default | Description |
|---|---|---|
| `POLL_INTERVAL` | `60` | Seconds between inbox checks |
| `CREDENTIALS_FILE` | `credentials.json` | Path to your OAuth2 JSON |
| `TOKEN_FILE` | `token.json` | Auto-generated auth token |
| `REPLIED_LOG` | `replied_ids.json` | Tracks replied message IDs |

You can extend `IGNORE_SENDER_PATTERNS`, `IGNORE_SUBJECT_PATTERNS`, and `IGNORE_HEADER_KEYS` in the script to tune the rule-based filter to your needs.

---

## Running continuously (Linux/macOS — background service)

```bash
# Keep running after terminal close
nohup python email_agent.py &> agent_output.log &
```

Or create a systemd service for automatic startup on boot.

---

## Files generated at runtime

| File | Purpose |
|---|---|
| `token.json` | Gmail OAuth2 token (auto-refreshed) |
| `replied_ids.json` | IDs of processed messages (prevents duplicate replies) |
| `email_agent.log` | Full activity log |
