# OpenJobAgent

An open-source, multi-AI, multi-SMTP desktop assistant that monitors LinkedIn posts from target recruiters and search feeds, strictly filters job openings against your profile, and sends tailored email applications with your CV attached.

## Download (Windows - No Python Required)
👉 **[Download OpenJobAgent.exe (Latest Release)](https://github.com/MohamedEssam-IT/OpenJobAgent/releases/latest)**

## Screenshot
<img width="1534" height="741" alt="OpenJobAgent Interface" src="https://github.com/user-attachments/assets/2ad64480-f61e-4689-842a-f269b0e5a275" />

## Features
- **Multi-AI Support:** Works with Google Gemini, OpenAI, Groq, DeepSeek, OpenRouter, **Ollama (100% free & local)**, or any OpenAI-compatible API.
- **Universal SMTP:** Built-in presets for Gmail, Outlook/M365, Yahoo, Zoho, and Custom SMTP servers.
- **Strict Anti-Hallucination Filtering:** Rejects mismatched roles, locations, and seniorities based on your configurable match threshold.
- **Duplicate & Quota Protection:** Saves hashes of analyzed posts (`seen_posts.csv`) and sent applications (`sent_emails.csv`) to prevent duplicate emails and save API quota.
- **Modern Desktop GUI:** Configure everything visually — no code editing required.

## Quick Start (Run from Source)
```bash
git clone [https://github.com/MohamedEssam-IT/OpenJobAgent.git](https://github.com/MohamedEssam-IT/OpenJobAgent.git)
cd OpenJobAgent
pip install -r requirements.txt
playwright install chromium
python gui_agent.py
