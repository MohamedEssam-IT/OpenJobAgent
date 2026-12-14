import csv
import hashlib
import json
import os
import random
import re
import smtplib
import sys
import time
from email.message import EmailMessage
from urllib.parse import quote
import requests
from playwright.sync_api import sync_playwright

# Ensure UTF-8 console/pipe output across Windows, GUI, and Task Scheduler
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Dynamic base directory (works from any folder, OS, or PyInstaller .exe)
BASE_DIR = os.path.dirname(
    os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__)
)
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
LOG_FILE = os.path.join(BASE_DIR, "sent_emails.csv")
SEEN_POSTS_FILE = os.path.join(BASE_DIR, "seen_posts.csv")
PROFILE_DIR = os.path.join(BASE_DIR, "linkedin_profile")

if not os.path.exists(CONFIG_PATH):
    print("[ERROR] config.json not found. Run gui_agent.py first and save your settings.")
    sys.exit(1)

with open(CONFIG_PATH, "r", encoding="utf-8") as f:
    CFG = json.load(f)

# AI Configuration
AI_PROVIDER = str(CFG.get("AI_PROVIDER", "Google Gemini")).strip()
AI_BASE_URL = str(CFG.get("AI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta")).strip().rstrip("/")
AI_MODEL = str(CFG.get("AI_MODEL", "gemini-2.5-flash")).strip()
AI_API_KEY = str(CFG.get("AI_API_KEY", "")).strip()
AI_REQUEST_DELAY = max(0, int(CFG.get("AI_REQUEST_DELAY", 5)))

# Email / SMTP Configuration
SMTP_HOST = str(CFG.get("SMTP_HOST", "smtp.gmail.com")).strip()
SMTP_PORT = int(CFG.get("SMTP_PORT", 465))
SMTP_SECURITY = str(CFG.get("SMTP_SECURITY", "SSL")).strip().upper()
EMAIL_USER = str(CFG.get("EMAIL_USER", "")).strip()
EMAIL_PASS = str(CFG.get("EMAIL_PASS", "")).strip()

# General & Safety Settings
CV_PATH = str(CFG.get("CV_PATH", "")).strip()
ATTACHMENT_NAME = str(CFG.get("ATTACHMENT_NAME", "CV.pdf")).strip() or "CV.pdf"
TEST_MODE = bool(CFG.get("TEST_MODE", True))
HEADLESS_MODE = bool(CFG.get("HEADLESS_MODE", False))
MAX_EMAILS_PER_RUN = max(1, int(CFG.get("MAX_EMAILS_PER_RUN", 10)))

# Targeting & Filtering
HR_PROFILES = [str(u).strip() for u in CFG.get("HR_PROFILES", []) if str(u).strip()]
KEYWORDS = [str(k).strip() for k in CFG.get("KEYWORDS", []) if str(k).strip()]
PREFILTER_KEYWORDS = [str(k).strip().lower() for k in CFG.get("PREFILTER_KEYWORDS", []) if str(k).strip()]
TARGET_LOCATIONS = str(CFG.get("TARGET_LOCATIONS", "Any")).strip()
EXCLUDED_ROLES = str(CFG.get("EXCLUDED_ROLES", "")).strip()
MIN_MATCH_SCORE = max(0, min(100, int(CFG.get("MIN_MATCH_SCORE", 75))))

MY_PROFILE = str(CFG.get("MY_PROFILE", "")).strip()
EMAIL_SIGNATURE = str(CFG.get("EMAIL_SIGNATURE", "")).strip()

# Human-like browsing pacing
HR_SCROLL_COUNT = 5
SEARCH_24H_SCROLL_COUNT = 12
SEARCH_WEEK_SCROLL_COUNT = 8
FEED_SCROLL_COUNT = 10
DELAY_BETWEEN_SEARCHES = (20, 45)


def to_activity_url(profile_url):
    clean = profile_url.split("?")[0].strip().rstrip("/")
    if "/recent-activity" in clean:
        return clean
    return f"{clean}/recent-activity/all/"


TARGET_URLS = (
    [to_activity_url(url) for url in HR_PROFILES]
    + [
        f'https://www.linkedin.com/search/results/content/?datePosted=%22past-24h%22&keywords={quote(kw)}&sortBy=%22date_posted%22'
        for kw in KEYWORDS
    ]
    + [
        f'https://www.linkedin.com/search/results/content/?datePosted=%22past-week%22&keywords={quote(kw)}&sortBy=%22date_posted%22'
        for kw in KEYWORDS
    ]
    + ["https://www.linkedin.com/feed/"]
)

EMAIL_REGEX = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
IGNORED_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg")


def get_post_hash(post_text, detected_emails):
    cleaned = re.sub(r"\b\d+\s*(?:m|h|d|w|mo|yr|s)\b", "", post_text.lower())
    cleaned = re.sub(r"\d+", "", cleaned)
    normalized = re.sub(r"\s+", " ", cleaned).strip()[:300]
    emails_part = ",".join(sorted(detected_emails))
    return hashlib.sha256(f"{emails_part}|{normalized}".encode("utf-8")).hexdigest()[:16]


def passes_local_prefilter(post_text):
    if not PREFILTER_KEYWORDS:
        return True
    cleaned = re.sub(r"[^\w\u0600-\u06FF]+", " ", post_text.lower())
    padded = f" {cleaned} "
    for kw in PREFILTER_KEYWORDS:
        if len(kw) <= 3:
            if f" {kw} " in padded:
                return True
        elif kw in padded:
            return True
    return False


def human_scroll(page):
    steps = random.randint(3, 5)
    for _ in range(steps):
        page.mouse.wheel(0, random.randint(200, 420))
        time.sleep(random.uniform(0.25, 0.65))

    if random.random() < 0.15:
        time.sleep(random.uniform(0.5, 1.2))
        page.mouse.wheel(0, -random.randint(150, 300))

    if random.random() < 0.2:
        time.sleep(random.uniform(9.0, 14.0))
    else:
        time.sleep(random.uniform(4.5, 8.5))


def load_sent_emails():
    if not os.path.exists(LOG_FILE):
        return set()
    with open(LOG_FILE, mode="r", encoding="utf-8", errors="ignore") as f:
        rows = list(csv.reader(f))
        return {row[0].strip().lower() for row in rows if row and "@" in row[0]}


def save_sent_email(email, subject):
    file_exists = os.path.exists(LOG_FILE)
    with open(LOG_FILE, mode="a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(["Email", "Subject", "Sent At"])
        writer.writerow([email.lower(), subject, time.strftime("%Y-%m-%d %H:%M")])


def load_seen_posts():
    if not os.path.exists(SEEN_POSTS_FILE):
        return set()
    with open(SEEN_POSTS_FILE, mode="r", encoding="utf-8", errors="ignore") as f:
        return {row[0].strip() for row in csv.reader(f) if row and row[0].strip() != "PostHash"}


def save_seen_post(post_hash, status, emails):
    file_exists = os.path.exists(SEEN_POSTS_FILE)
    with open(SEEN_POSTS_FILE, mode="a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(["PostHash", "Status", "Emails", "Checked At"])
        writer.writerow([post_hash, status, ";".join(emails), time.strftime("%Y-%m-%d %H:%M")])


def extract_json_object(raw_text):
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.DOTALL).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            raise ValueError(f"Model did not return valid JSON: {text[:200]}")
        data = json.loads(match.group(0))
    if isinstance(data, list) and data:
        data = data[0]
    return data


def call_ai_model(prompt):
    """Universal AI caller supporting Gemini REST API and any OpenAI-compatible API (OpenAI, Groq, DeepSeek, OpenRouter, Ollama)."""
    if AI_PROVIDER == "Google Gemini":
        url = f"{AI_BASE_URL}/models/{AI_MODEL}:generateContent"
        headers = {"Content-Type": "application/json"}
        params = {"key": AI_API_KEY}
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
        }
        resp = requests.post(url, headers=headers, params=params, json=payload, timeout=60)
        if resp.status_code == 429:
            raise RuntimeError("429 RESOURCE_EXHAUSTED")
        resp.raise_for_status()
        body = resp.json()
        return body["candidates"][0]["content"]["parts"][0]["text"]

    # OpenAI-compatible endpoint (OpenAI, Groq, DeepSeek, OpenRouter, Ollama, Custom)
    url = f"{AI_BASE_URL}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if AI_API_KEY:
        headers["Authorization"] = f"Bearer {AI_API_KEY}"
    payload = {
        "model": AI_MODEL,
        "messages": [
            {"role": "system", "content": "You are a strict career filter. Always respond with valid JSON only."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=90)
    if resp.status_code == 429:
        raise RuntimeError("429 RESOURCE_EXHAUSTED")
    resp.raise_for_status()
    body = resp.json()
    return body["choices"][0]["message"]["content"]


def analyze_post_with_ai(post_text, detected_emails):
    prompt = f"""
    You are a STRICT career filter and assistant. Your #1 job is to REJECT mismatched jobs so the candidate NEVER applies to roles outside their actual background.

    CANDIDATE PROFILE:
    {MY_PROFILE}

    TARGET LOCATIONS:
    {TARGET_LOCATIONS or "Any"}

    EXCLUDED ROLES / TOPICS (MUST REJECT):
    {EXCLUDED_ROLES or "None specified"}

    DETECTED EMAILS IN POST:
    {", ".join(detected_emails)}

    LINKEDIN POST:
    {post_text}

    STRICT FILTERING RULES (Set is_relevant = false if ANY apply):
    1. NOT a genuine job opening with an HR/recruiter email (reject spam, ads, courses, or job seekers posting their own CV).
    2. Location does not match TARGET LOCATIONS (unless remote is explicitly allowed).
    3. Role matches any item in EXCLUDED ROLES / TOPICS or is significantly above/below the candidate's experience level.
    4. More than 30% of the mandatory skills required in the post are NOT present in CANDIDATE PROFILE.

    WRITING RULES (ONLY if is_relevant = true and match_score >= {MIN_MATCH_SCORE}):
    - Write in English (unless the post is strictly in another language and asks for applications in that language).
    - Keep the email body concise (3 short paragraphs, max 120 words).
    - STRICT HONESTY: ONLY mention skills, tools, and certifications explicitly listed in CANDIDATE PROFILE. Never fabricate experience.
    - Mention that the CV is attached.
    - NEVER use placeholders like [Name], [Company], or brackets. Use "Dear Hiring Team," if no recruiter name is stated.
    - Do NOT include a sign-off or signature (it will be appended automatically).
    - If the post specifies a required Subject line format, follow it strictly.

    Return ONLY a valid JSON object with these exact keys:
    {{
      "is_relevant": true or false,
      "match_score": 0 to 100,
      "hr_email": "extracted email from DETECTED EMAILS IN POST or empty string",
      "subject": "tailored subject line",
      "body": "tailored email body without signature",
      "reason": "short reason for accepting or rejecting"
    }}
    """

    for attempt in range(1, 4):
        try:
            if AI_REQUEST_DELAY > 0:
                time.sleep(AI_REQUEST_DELAY)
            raw = call_ai_model(prompt)
            data = extract_json_object(raw)

            try:
                score = int(data.get("match_score", 0))
            except (ValueError, TypeError):
                score = 0
            data["match_score"] = score

            if score < MIN_MATCH_SCORE:
                data["is_relevant"] = False

            hr_email = str(data.get("hr_email", "")).strip().lower()
            if hr_email and hr_email not in detected_emails:
                hr_email = detected_emails[0] if detected_emails else ""
            data["hr_email"] = hr_email

            body = str(data.get("body", "")).strip()
            if body:
                data["body"] = f"{body}\n\n{EMAIL_SIGNATURE}" if EMAIL_SIGNATURE else body
            return data
        except Exception as e:
            if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                wait_time = 20 * attempt
                print(f"[RATE LIMIT] Provider limit hit. Waiting {wait_time}s before retry {attempt}/3...")
                time.sleep(wait_time)
            else:
                raise

    raise RuntimeError("Exceeded AI rate limit after 3 retries.")


def send_email_smtp(to_email, subject, body):
    msg = EmailMessage()
    msg["From"] = EMAIL_USER
    msg["To"] = EMAIL_USER if TEST_MODE else to_email
    msg["Subject"] = f"[TEST -> {to_email}] {subject}" if TEST_MODE else subject
    msg.set_content(body)

    with open(CV_PATH, "rb") as f:
        msg.add_attachment(
            f.read(),
            maintype="application",
            subtype="pdf",
            filename=ATTACHMENT_NAME,
        )

    clean_pass = EMAIL_PASS.replace(" ", "") if "gmail" in SMTP_HOST.lower() else EMAIL_PASS
    if SMTP_SECURITY == "SSL":
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=30) as smtp:
            smtp.login(EMAIL_USER, clean_pass)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=30) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
            smtp.login(EMAIL_USER, clean_pass)
            smtp.send_message(msg)


def scrape_posts_from_urls():
    posts_with_emails = []
    seen_hashes_in_run = set()

    with sync_playwright() as p:
        browser = p.chromium.launch_persistent_context(
            user_data_dir=PROFILE_DIR,
            headless=HEADLESS_MODE,
        )
        try:
            page = browser.pages[0] if browser.pages else browser.new_page()

            for idx, url in enumerate(TARGET_URLS, start=1):
                if "/recent-activity" in url:
                    label, scrolls = "HR Profile", HR_SCROLL_COUNT
                elif "past-24h" in url:
                    label, scrolls = "24h Search", SEARCH_24H_SCROLL_COUNT
                elif "past-week" in url:
                    label, scrolls = "Week Search", SEARCH_WEEK_SCROLL_COUNT
                else:
                    label, scrolls = "News Feed", FEED_SCROLL_COUNT

                print(f"\n[INFO] Scanning URL {idx}/{len(TARGET_URLS)} ({label})...")
                try:
                    page.goto(url, timeout=60000)

                    if "login" in page.url or "checkpoint" in page.url:
                        if HEADLESS_MODE:
                            print("[ERROR] LinkedIn session expired. Uncheck HEADLESS_MODE in GUI and run once to log in.")
                            return posts_with_emails

                        print("[ACTION REQUIRED] Log in to LinkedIn in the browser window (waiting up to 3 minutes)...")
                        logged_in = False
                        for _ in range(90):
                            time.sleep(2)
                            if "login" not in page.url and "checkpoint" not in page.url:
                                logged_in = True
                                break
                        if not logged_in:
                            print("[ERROR] Login timed out after 3 minutes.")
                            return posts_with_emails
                        print("[INFO] Login detected! Continuing...")
                        page.goto(url, timeout=60000)

                    time.sleep(random.uniform(5.0, 8.0))

                    for step in range(scrolls):
                        human_scroll(page)
                        if (step + 1) % 3 == 0:
                            show_more = page.locator(
                                "button:has-text('Show more results'), button:has-text('عرض المزيد من النتائج')"
                            )
                            try:
                                if show_more.count() > 0 and show_more.first.is_visible():
                                    show_more.first.click(timeout=2000)
                                    time.sleep(random.uniform(3.5, 6.0))
                            except Exception:
                                pass

                    more_buttons = page.locator(
                        "button:has-text('...more'), button:has-text('see more'), button:has-text('المزيد'), button.feed-shared-inline-show-more-text__see-more-less-toggle"
                    ).all()
                    for btn in more_buttons[:60]:
                        try:
                            if btn.is_visible():
                                btn.click(timeout=1000)
                                time.sleep(random.uniform(0.4, 1.2))
                        except Exception:
                            continue

                    time.sleep(random.uniform(2.0, 4.0))

                    selectors = [
                        "div.feed-shared-update-v2",
                        "div[data-urn*='activity']",
                        "div[role='listitem']",
                        "article",
                    ]
                    elements = []
                    for sel in selectors:
                        found = page.locator(sel).all()
                        if len(found) > 0:
                            print(f"[DEBUG] Matched '{sel}' -> {len(found)} posts loaded.")
                            elements = found
                            break

                    url_email_posts = 0
                    for el in elements:
                        try:
                            text = el.inner_text().strip()
                            found_emails = sorted({
                                e.lower()
                                for e in EMAIL_REGEX.findall(text)
                                if not e.lower().endswith(IGNORED_EXTENSIONS)
                            })
                            if not found_emails:
                                continue

                            post_hash = get_post_hash(text, found_emails)
                            if post_hash not in seen_hashes_in_run:
                                seen_hashes_in_run.add(post_hash)
                                posts_with_emails.append((post_hash, text, found_emails))
                                url_email_posts += 1
                        except Exception:
                            continue

                    print(f"[INFO] Found {url_email_posts} new posts with valid emails in this URL.")

                except Exception as e:
                    print(f"[WARN] Skipped URL {idx} due to error: {e}")

                if idx < len(TARGET_URLS):
                    wait_sec = random.randint(*DELAY_BETWEEN_SEARCHES)
                    print(f"[INFO] Waiting {wait_sec}s before next search...")
                    time.sleep(wait_sec)
        finally:
            browser.close()

    return posts_with_emails


def main():
    if AI_PROVIDER != "Ollama (Local / Free)" and not AI_API_KEY:
        print(f"[ERROR] API Key is required for {AI_PROVIDER}. Configure it in gui_agent.py -> AI & Email.")
        return
    if not EMAIL_USER or not EMAIL_PASS or not SMTP_HOST:
        print("[ERROR] SMTP Email settings are incomplete. Configure them in gui_agent.py -> AI & Email.")
        return
    if not CV_PATH or not os.path.exists(CV_PATH):
        print(f"[ERROR] CV file not found at: {CV_PATH}")
        return
    if not MY_PROFILE:
        print("[ERROR] Candidate profile is empty. Fill it in gui_agent.py -> Profile & Signature.")
        return

    sent_emails = load_sent_emails()
    seen_posts = load_seen_posts()

    print(f"[INFO] Starting OpenJobAgent | AI: {AI_PROVIDER} ({AI_MODEL}) | SMTP: {SMTP_HOST}")
    posts = scrape_posts_from_urls()
    print(f"\n[INFO] Total unique posts with REAL emails found: {len(posts)}")

    matched_count = 0
    for idx, (post_hash, post_text, detected_emails) in enumerate(posts, start=1):
        if matched_count >= MAX_EMAILS_PER_RUN:
            print(f"[INFO] Reached safe limit ({MAX_EMAILS_PER_RUN} emails/run). Stopping.")
            break

        if post_hash in seen_posts:
            print(f"[SKIP] Post {idx}/{len(posts)} already analyzed previously.")
            continue

        if all(e in sent_emails for e in detected_emails):
            print(f"[SKIP] Post {idx}/{len(posts)} already sent to: {detected_emails}")
            continue

        if not passes_local_prefilter(post_text):
            print(f"[PREFILTER SKIP] Post {idx}/{len(posts)} did not match pre-filter keywords ({detected_emails})")
            save_seen_post(post_hash, "PREFILTER_SKIP", detected_emails)
            seen_posts.add(post_hash)
            continue

        try:
            print(f"\n[INFO] Analyzing post {idx}/{len(posts)} ({detected_emails})...")
            result = analyze_post_with_ai(post_text, detected_emails)
            hr_email = result.get("hr_email", "").strip().lower()
            score = result.get("match_score", 0)
            subject = str(result.get("subject", "")).strip()
            body = str(result.get("body", "")).strip()

            if result.get("is_relevant") and hr_email and subject and body:
                if hr_email in sent_emails:
                    print(f"[SKIP] Already sent to: {hr_email}")
                    save_seen_post(post_hash, "ALREADY_SENT", detected_emails)
                    seen_posts.add(post_hash)
                    continue

                print(f"[MATCH {score}%] Sending email ({'TEST MODE' if TEST_MODE else 'LIVE'}) -> {hr_email}")
                send_email_smtp(hr_email, subject, body)
                matched_count += 1

                if not TEST_MODE:
                    save_sent_email(hr_email, subject)
                    save_seen_post(post_hash, f"SENT_{score}", detected_emails)
                sent_emails.add(hr_email)
                seen_posts.add(post_hash)

                delay = random.randint(5, 10) if TEST_MODE else random.randint(90, 180)
                time.sleep(delay)
            else:
                print(f"[IGNORED {score}%] {result.get('reason')}")
                save_seen_post(post_hash, f"IGNORED_{score}", detected_emails)
                seen_posts.add(post_hash)
        except Exception as e:
            print(f"[ERROR] Failed processing post {idx}: {e}")

    print(f"\n[DONE] Run completed. Total emails sent: {matched_count}")


if __name__ == "__main__":
    main()