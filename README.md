# OpenJobAgent

An open-source, multi-AI, multi-SMTP desktop assistant that monitors LinkedIn posts from target recruiters and search feeds, strictly filters job openings against your profile, and sends tailored email applications with your CV attached.

## Download & Quick Start (Windows — One-Click Launcher)
👉 **[Download OpenJobAgent-Bundle.zip (Latest Release)](https://github.com/MohamedEssam-IT/OpenJobAgent/releases/latest)**

### Prerequisites
- **Python 3.10+** installed on Windows ([Download Python](https://www.python.org/downloads/) — make sure to check **"Add Python to PATH"** during installation).
- **Microsoft Edge** or **Google Chrome** installed (detected automatically).

### How to Run
1. Download and extract **`OpenJobAgent-Bundle.zip`** from the latest release.
2. Double-click **`Run_OpenJobAgent.bat`**.
   - **First run:** Automatically creates a `.venv`, installs dependencies, and sets up Playwright Chromium.
   - **Next runs:** Opens the GUI immediately.
3. Configure your **AI Provider & API Key**, **SMTP Email**, **Targets & Filters**, and **Profile & Signature**, then click **Save**.
4. Keep **`TEST_MODE`** enabled on your first run to verify matches before sending live emails.
5. *(Optional)* Open the **Auto-Schedule** tab to schedule daily or hourly silent background runs via Windows Task Scheduler.

## Screenshot
<img width="1534" height="741" alt="OpenJobAgent Interface" src="https://github.com/user-attachments/assets/2ad64480-f61e-4689-842a-f269b0e5a275" />

## Features
- **Multi-AI Support:** Works with Google Gemini, OpenAI, Groq, DeepSeek, OpenRouter, **Ollama (100% free & local)**, or any OpenAI-compatible API.
- **Universal SMTP:** Built-in presets for Gmail, Outlook/M365, Yahoo, Zoho, and Custom SMTP servers.
- **Built-in Auto-Schedule (Windows):** Schedule daily or hourly silent background runs directly from the GUI using Windows Task Scheduler (`pythonw.exe`).
- **Strict Anti-Hallucination Filtering:** Rejects mismatched roles, locations, and seniorities based on your configurable match threshold.
- **Duplicate & Quota Protection:** Saves hashes of analyzed posts (`seen_posts.csv`) and sent applications (`sent_emails.csv`) to prevent duplicate emails and save API quota.
- **Modern Desktop GUI:** Configure everything visually — no code editing required.

## Manual Setup (Run from Source)
```bash
git clone [https://github.com/MohamedEssam-IT/OpenJobAgent.git](https://github.com/MohamedEssam-IT/OpenJobAgent.git)
cd OpenJobAgent
pip install -r requirements.txt
playwright install chromium
python gui_agent.py
```
