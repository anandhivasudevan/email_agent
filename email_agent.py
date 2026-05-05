"""
AI-Powered Email Auto-Reply Agent
Uses Gmail API + Gemini API to intelligently filter and respond to emails.
"""

import os
import base64
import time
import json
import logging
import re
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

import google.generativeai as genai
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

# ─────────────────────────────────────────────
# CONFIGURATION
# ─────────────────────────────────────────────
SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.modify",
]

CREDENTIALS_FILE = "credentials.json"   # OAuth2 client secrets from Google Cloud Console
TOKEN_FILE       = "token.json"         # Auto-generated after first login
GEMINI_API_KEY   = os.getenv("GEMINI_API_KEY", "YOUR_GEMINI_API_KEY_HERE")
POLL_INTERVAL    = 60                   # seconds between inbox checks
REPLIED_LOG      = "replied_ids.json"   # persist replied message IDs across restarts

# ─────────────────────────────────────────────
# LOGGING
# ─────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("email_agent.log"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# SMART FILTER — patterns that mark an email as ignorable
# ─────────────────────────────────────────────
IGNORE_SENDER_PATTERNS = [
    r"no.?reply",
    r"noreply",
    r"donotreply",
    r"do.not.reply",
    r"mailer.daemon",
    r"postmaster",
    r"notifications?@",
    r"alerts?@",
    r"support@.*\.(com|io|net)$",   # generic support addresses
    r"newsletter",
    r"marketing",
    r"promotions?@",
    r"bounce",
    r"automail",
    r"automated",
]

IGNORE_SUBJECT_PATTERNS = [
    r"unsubscribe",
    r"verify your (email|account)",
    r"confirm your (email|subscription)",
    r"your (order|receipt|invoice|shipment)",
    r"password reset",
    r"account (activity|alert|notification)",
    r"\[?spam\]?",
    r"newsletter",
    r"% off|discount|sale|promo|coupon|deal",
    r"you('ve| have) been (selected|chosen|invited)",
    r"congratulations.*won",
]

IGNORE_HEADER_KEYS = [
    "x-auto-response-suppress",
    "auto-submitted",
    "x-mailer",             # bulk mailers
    "list-unsubscribe",     # mailing lists
    "precedence",           # bulk / list / junk
    "x-campaign-id",
    "x-mailchimp",
    "x-sendgrid",
]


def is_ignorable(msg_headers: dict, snippet: str) -> bool:
    """Return True if the email should be skipped."""
    sender  = msg_headers.get("From", "").lower()
    subject = msg_headers.get("Subject", "").lower()

    # 1. Sender heuristics
    for pat in IGNORE_SENDER_PATTERNS:
        if re.search(pat, sender, re.IGNORECASE):
            log.info("  ↳ SKIP (sender pattern '%s'): %s", pat, sender)
            return True

    # 2. Subject heuristics
    for pat in IGNORE_SUBJECT_PATTERNS:
        if re.search(pat, subject, re.IGNORECASE):
            log.info("  ↳ SKIP (subject pattern '%s'): %s", pat, subject)
            return True

    # 3. Special email headers
    for key in IGNORE_HEADER_KEYS:
        value = msg_headers.get(key, "").lower()
        if value and value not in ("normal", "no", ""):
            log.info("  ↳ SKIP (header '%s: %s')", key, value)
            return True

    return False


# ─────────────────────────────────────────────
# GMAIL HELPERS
# ─────────────────────────────────────────────
def get_gmail_service():
    """Authenticate and return a Gmail API service object."""
    creds = None

    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_FILE, "w") as f:
            f.write(creds.to_json())

    return build("gmail", "v1", credentials=creds)


def parse_headers(headers: list) -> dict:
    return {h["name"]: h["value"] for h in headers}


def decode_body(payload: dict) -> str:
    """Recursively extract plain-text body from a Gmail message payload."""
    body = ""

    if payload.get("mimeType") == "text/plain":
        data = payload.get("body", {}).get("data", "")
        if data:
            body = base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")

    elif payload.get("mimeType", "").startswith("multipart/"):
        for part in payload.get("parts", []):
            body += decode_body(part)

    return body


def get_unread_emails(service, max_results: int = 20) -> list:
    """Fetch unread emails from the inbox."""
    result = (
        service.users()
        .messages()
        .list(userId="me", labelIds=["INBOX", "UNREAD"], maxResults=max_results)
        .execute()
    )
    return result.get("messages", [])


def get_full_message(service, msg_id: str) -> dict:
    return service.users().messages().get(userId="me", id=msg_id, format="full").execute()


def mark_as_read(service, msg_id: str):
    service.users().messages().modify(
        userId="me", id=msg_id, body={"removeLabelIds": ["UNREAD"]}
    ).execute()


def send_reply(service, original_msg: dict, headers: dict, reply_text: str):
    """Send a reply to the original message, preserving threading."""
    to      = headers.get("From", "")
    subject = headers.get("Subject", "")
    msg_id  = headers.get("Message-ID", "")

    if not subject.lower().startswith("re:"):
        subject = "Re: " + subject

    mime = MIMEMultipart()
    mime["To"]         = to
    mime["Subject"]    = subject
    mime["In-Reply-To"] = msg_id
    mime["References"] = msg_id
    mime.attach(MIMEText(reply_text, "plain"))

    raw = base64.urlsafe_b64encode(mime.as_bytes()).decode()
    thread_id = original_msg.get("threadId")

    service.users().messages().send(
        userId="me",
        body={"raw": raw, "threadId": thread_id},
    ).execute()
    log.info("  ↳ REPLY SENT to %s", to)


# ─────────────────────────────────────────────
# GEMINI — FILTER + REPLY GENERATION
# ─────────────────────────────────────────────
def setup_gemini():
    genai.configure(api_key=GEMINI_API_KEY)
    return genai.GenerativeModel("gemini-1.5-flash")


def gemini_classify_and_reply(model, sender: str, subject: str, body: str) -> dict:
    """
    Ask Gemini to:
      1. Decide if the email deserves a reply (is_human: true/false)
      2. Generate a short, polite reply if yes.

    Returns: {"is_human": bool, "reply": str | None, "reason": str}
    """
    prompt = f"""You are an intelligent email assistant. Analyze the email below and respond with a JSON object only (no markdown, no explanation outside JSON).

Email Details:
From: {sender}
Subject: {subject}
Body:
{body[:3000]}

Respond ONLY with this JSON structure:
{{
  "is_human": true or false,
  "reason": "one-sentence reason for your decision",
  "reply": "your polished reply text (null if is_human is false)"
}}

Rules:
- is_human = false for: newsletters, automated alerts, promotional emails, OTP/verification emails, shipping notifications, bulk mail, or any message where a human isn't personally writing to the recipient.
- is_human = true only when a real person is clearly addressing the recipient with a question, request, or message that warrants a reply.
- If is_human is true, write a concise (3-5 sentences), professional, and warm reply. Sign it as "Your AI Assistant".
- Never reveal you are an AI unless directly asked.
"""

    try:
        response = model.generate_content(prompt)
        text = response.text.strip()
        # Strip possible ```json fences
        text = re.sub(r"^```json\s*|```$", "", text, flags=re.MULTILINE).strip()
        return json.loads(text)
    except Exception as e:
        log.error("Gemini error: %s", e)
        return {"is_human": False, "reason": "Gemini call failed", "reply": None}


# ─────────────────────────────────────────────
# REPLIED IDs — persist across restarts
# ─────────────────────────────────────────────
def load_replied_ids() -> set:
    if os.path.exists(REPLIED_LOG):
        with open(REPLIED_LOG) as f:
            return set(json.load(f))
    return set()


def save_replied_ids(ids: set):
    with open(REPLIED_LOG, "w") as f:
        json.dump(list(ids), f)


# ─────────────────────────────────────────────
# MAIN LOOP
# ─────────────────────────────────────────────
def run_agent():
    log.info("=== Email Auto-Reply Agent starting ===")
    service      = get_gmail_service()
    gemini_model = setup_gemini()
    replied_ids  = load_replied_ids()

    while True:
        try:
            log.info("Checking inbox… (%s)", datetime.now().strftime("%H:%M:%S"))
            messages = get_unread_emails(service)

            if not messages:
                log.info("  No new unread emails.")
            else:
                log.info("  Found %d unread email(s).", len(messages))

            for meta in messages:
                msg_id = meta["id"]
                if msg_id in replied_ids:
                    continue

                msg     = get_full_message(service, msg_id)
                headers = parse_headers(msg["payload"].get("headers", []))
                sender  = headers.get("From", "")
                subject = headers.get("Subject", "(no subject)")
                snippet = msg.get("snippet", "")

                log.info("Processing: [%s] '%s'", sender, subject)

                # ── Stage 1: rule-based fast filter ──
                if is_ignorable(headers, snippet):
                    mark_as_read(service, msg_id)
                    replied_ids.add(msg_id)
                    save_replied_ids(replied_ids)
                    continue

                # ── Stage 2: decode full body ──
                body = decode_body(msg["payload"])
                if not body.strip():
                    body = snippet   # fallback to Gmail snippet

                # ── Stage 3: Gemini classify + generate reply ──
                result = gemini_classify_and_reply(gemini_model, sender, subject, body)
                log.info("  Gemini decision — is_human: %s | %s",
                         result.get("is_human"), result.get("reason"))

                if result.get("is_human") and result.get("reply"):
                    send_reply(service, msg, headers, result["reply"])
                    mark_as_read(service, msg_id)
                    replied_ids.add(msg_id)
                    save_replied_ids(replied_ids)
                else:
                    # Non-human email: just mark read, skip reply
                    mark_as_read(service, msg_id)
                    replied_ids.add(msg_id)
                    save_replied_ids(replied_ids)

        except HttpError as e:
            log.error("Gmail API error: %s", e)
        except Exception as e:
            log.exception("Unexpected error: %s", e)

        log.info("Sleeping %ds…\n", POLL_INTERVAL)
        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    run_agent()
