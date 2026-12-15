import csv
import json
import os
import re
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

BASE_DIR = os.path.dirname(
    os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__)
)
SCRIPT_PATH = os.path.join(BASE_DIR, "job_agent.py")
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
SENT_CSV = os.path.join(BASE_DIR, "sent_emails.csv")
SEEN_CSV = os.path.join(BASE_DIR, "seen_posts.csv")
LOG_FILE = os.path.join(BASE_DIR, "agent_log.txt")
TASK_NAME = "OpenJobAgent_Auto"

AI_PRESETS = {
    "Google Gemini": ("https://generativelanguage.googleapis.com/v1beta", "gemini-2.5-flash"),
    "OpenAI": ("https://api.openai.com/v1", "gpt-4o-mini"),
    "Groq (Free Tier)": ("https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"),
    "DeepSeek": ("https://api.deepseek.com/v1", "deepseek-chat"),
    "OpenRouter": ("https://openrouter.ai/api/v1", "meta-llama/llama-3.3-70b-instruct:free"),
    "Ollama (Local / Free)": ("http://localhost:11434/v1", "llama3.2"),
    "Custom OpenAI-Compatible": ("", ""),
}

SMTP_PRESETS = {
    "Gmail": ("smtp.gmail.com", 465, "SSL"),
    "Outlook / Microsoft 365": ("smtp.office365.com", 587, "STARTTLS"),
    "Yahoo": ("smtp.mail.yahoo.com", 465, "SSL"),
    "Zoho": ("smtp.zoho.com", 465, "SSL"),
    "Custom SMTP": ("", 587, "STARTTLS"),
}

DEFAULT_CONFIG = {
    "AI_PROVIDER": "Google Gemini",
    "AI_BASE_URL": "https://generativelanguage.googleapis.com/v1beta",
    "AI_MODEL": "gemini-2.5-flash",
    "AI_API_KEY": "",
    "AI_REQUEST_DELAY": 5,
    "SMTP_PROVIDER": "Gmail",
    "SMTP_HOST": "smtp.gmail.com",
    "SMTP_PORT": 465,
    "SMTP_SECURITY": "SSL",
    "EMAIL_USER": "",
    "EMAIL_PASS": "",
    "CV_PATH": "",
    "ATTACHMENT_NAME": "My_CV.pdf",
    "TEST_MODE": True,
    "HEADLESS_MODE": False,
    "MAX_EMAILS_PER_RUN": 10,
    "HR_PROFILES": [],
    "KEYWORDS": ["hiring", "job opening"],
    "PREFILTER_KEYWORDS": [],
    "TARGET_LOCATIONS": "Remote, or your target country/city",
    "EXCLUDED_ROLES": "Senior Manager, Director, VP, Intern",
    "MIN_MATCH_SCORE": 75,
    "MY_PROFILE": "Paste your skills, experience level, certifications, and target roles here.",
    "EMAIL_SIGNATURE": "Best regards,\nYour Name\nYour Title\nPhone: +000 000 0000\nLinkedIn: https://linkedin.com/in/your-profile",
    "SCHEDULE_TYPE": "Daily",
    "SCHEDULE_TIME": "09:00",
    "SCHEDULE_HOURS": 6,
}


class OpenJobAgentGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("OpenJobAgent — Universal AI LinkedIn Job Assistant")
        self.root.geometry("940x710")
        self.root.configure(bg="#121212")
        self.process = None

        self.config = self.load_config()

        self.test_mode_var = tk.BooleanVar(value=self.config["TEST_MODE"])
        self.headless_var = tk.BooleanVar(value=self.config["HEADLESS_MODE"])
        self.show_secrets_var = tk.BooleanVar(value=False)

        self._setup_styles()
        self._build_ui()
        self.refresh_stats()
        self.refresh_schedule_status()
        self.load_recent_log()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TNotebook", background="#121212", borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            background="#1E1E1E",
            foreground="#BDBDBD",
            padding=[14, 8],
            font=("Segoe UI", 10, "bold"),
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", "#1565C0")],
            foreground=[("selected", "#FFFFFF")],
        )
        style.configure("TCombobox", fieldbackground="#2C2C2C", background="#333333", foreground="#FFFFFF")

    def load_config(self):
        cfg = DEFAULT_CONFIG.copy()
        if os.path.exists(CONFIG_PATH):
            try:
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    cfg.update(json.load(f))
            except Exception as e:
                messagebox.showwarning("Config Warning", f"Error reading config.json, using defaults:\n{e}")
        return cfg

    def save_all_config(self, show_popup=True):
        try:
            smtp_port = int(self.smtp_port_entry.get().strip())
            max_emails = int(self.max_emails_entry.get().strip())
            ai_delay = int(self.ai_delay_entry.get().strip())
            min_score = int(self.min_score_entry.get().strip())
            sched_hours = int(self.sched_hours_combo.get().strip())
            if max_emails < 1 or ai_delay < 0 or not (0 <= min_score <= 100) or not (1 <= sched_hours <= 23):
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid Numbers", "Check SMTP Port, Delay, Max Emails, and Match Score (0-100).")
            return False

        hr_lines = [l.strip() for l in self.hr_text.get("1.0", tk.END).splitlines() if l.strip()]
        kw_lines = [l.strip() for l in self.kw_text.get("1.0", tk.END).splitlines() if l.strip()]
        pf_lines = [k.strip() for k in self.prefilter_entry.get().split(",") if k.strip()]

        self.config = {
            "AI_PROVIDER": self.ai_provider_combo.get().strip(),
            "AI_BASE_URL": self.ai_url_entry.get().strip(),
            "AI_MODEL": self.ai_model_entry.get().strip(),
            "AI_API_KEY": self.ai_key_entry.get().strip(),
            "AI_REQUEST_DELAY": ai_delay,
            "SMTP_PROVIDER": self.smtp_provider_combo.get().strip(),
            "SMTP_HOST": self.smtp_host_entry.get().strip(),
            "SMTP_PORT": smtp_port,
            "SMTP_SECURITY": self.smtp_sec_combo.get().strip(),
            "EMAIL_USER": self.email_user_entry.get().strip(),
            "EMAIL_PASS": self.email_pass_entry.get().strip(),
            "CV_PATH": self.cv_path_entry.get().strip(),
            "ATTACHMENT_NAME": self.attach_name_entry.get().strip() or "CV.pdf",
            "TEST_MODE": self.test_mode_var.get(),
            "HEADLESS_MODE": self.headless_var.get(),
            "MAX_EMAILS_PER_RUN": max_emails,
            "HR_PROFILES": hr_lines,
            "KEYWORDS": kw_lines,
            "PREFILTER_KEYWORDS": pf_lines,
            "TARGET_LOCATIONS": self.locations_entry.get().strip(),
            "EXCLUDED_ROLES": self.excluded_entry.get().strip(),
            "MIN_MATCH_SCORE": min_score,
            "MY_PROFILE": self.profile_text.get("1.0", tk.END).strip(),
            "EMAIL_SIGNATURE": self.signature_text.get("1.0", tk.END).strip(),
            "SCHEDULE_TYPE": self.sched_type_combo.get().strip(),
            "SCHEDULE_TIME": self.sched_time_entry.get().strip() or "09:00",
            "SCHEDULE_HOURS": sched_hours,
        }

        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(self.config, f, indent=2, ensure_ascii=False)

        self.append_log("[GUI] Settings saved to config.json.\n")
        if show_popup:
            messagebox.showinfo("Saved", "All settings saved to config.json!")
        return True

    def _build_ui(self):
        header = tk.Frame(self.root, bg="#1E1E1E", pady=12, padx=16)
        header.pack(fill="x")

        tk.Label(
            header, text="OpenJobAgent",
            font=("Segoe UI", 16, "bold"), fg="#FFFFFF", bg="#1E1E1E",
        ).pack(side="left")

        tk.Label(
            header, text="Open-Source Multi-AI & SMTP Job Assistant",
            font=("Segoe UI", 9), fg="#90CAF9", bg="#1E1E1E", padx=12,
        ).pack(side="left", pady=(4, 0))

        self.status_label = tk.Label(
            header, text="● Idle",
            font=("Segoe UI", 11, "bold"), fg="#9E9E9E", bg="#1E1E1E",
        )
        self.status_label.pack(side="right")

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(expand=True, fill="both", padx=12, pady=12)

        self.tab_dashboard = tk.Frame(self.notebook, bg="#121212")
        self.tab_providers = tk.Frame(self.notebook, bg="#121212")
        self.tab_targets = tk.Frame(self.notebook, bg="#121212")
        self.tab_profile = tk.Frame(self.notebook, bg="#121212")
        self.tab_schedule = tk.Frame(self.notebook, bg="#121212")

        self.notebook.add(self.tab_dashboard, text="  Dashboard  ")
        self.notebook.add(self.tab_providers, text="  AI & Email (SMTP)  ")
        self.notebook.add(self.tab_targets, text="  Targets & Filters  ")
        self.notebook.add(self.tab_profile, text="  Profile & Signature  ")
        self.notebook.add(self.tab_schedule, text="  Auto-Schedule  ")

        self._build_dashboard_tab()
        self._build_providers_tab()
        self._build_targets_tab()
        self._build_profile_tab()
        self._build_schedule_tab()

    # ---------------- TAB 1: DASHBOARD ----------------
    def _build_dashboard_tab(self):
        stats_frame = tk.Frame(self.tab_dashboard, bg="#121212", pady=10)
        stats_frame.pack(fill="x")

        self.sent_card = self._make_stat_card(stats_frame, "Emails Sent", "0", "#4CAF50")
        self.sent_card.pack(side="left", expand=True, fill="x", padx=(0, 8))

        self.seen_card = self._make_stat_card(stats_frame, "Posts Analyzed", "0", "#2196F3")
        self.seen_card.pack(side="left", expand=True, fill="x", padx=(8, 0))

        ctrl_frame = tk.Frame(self.tab_dashboard, bg="#1E1E1E", pady=12, padx=14)
        ctrl_frame.pack(fill="x", pady=(0, 10))

        self.start_btn = tk.Button(
            ctrl_frame, text="▶ Start Bot", command=self.start_bot,
            bg="#2E7D32", fg="white", font=("Segoe UI", 10, "bold"),
            relief="flat", padx=16, pady=6, cursor="hand2",
        )
        self.start_btn.pack(side="left", padx=(0, 8))

        self.stop_btn = tk.Button(
            ctrl_frame, text="■ Stop", command=self.stop_bot,
            bg="#C62828", fg="white", font=("Segoe UI", 10, "bold"),
            relief="flat", padx=16, pady=6, state="disabled", cursor="hand2",
        )
        self.stop_btn.pack(side="left", padx=(0, 16))

        tk.Checkbutton(
            ctrl_frame, text="TEST_MODE (Send to self)", variable=self.test_mode_var,
            command=lambda: self.save_all_config(show_popup=False),
            bg="#1E1E1E", fg="#E0E0E0", selectcolor="#333333",
            activebackground="#1E1E1E", activeforeground="#FFFFFF", font=("Segoe UI", 9),
        ).pack(side="left", padx=(0, 10))

        tk.Checkbutton(
            ctrl_frame, text="HEADLESS_MODE", variable=self.headless_var,
            command=lambda: self.save_all_config(show_popup=False),
            bg="#1E1E1E", fg="#E0E0E0", selectcolor="#333333",
            activebackground="#1E1E1E", activeforeground="#FFFFFF", font=("Segoe UI", 9),
        ).pack(side="left")

        tk.Button(
            ctrl_frame, text="📂 Folder", command=self.open_folder,
            bg="#333333", fg="white", relief="flat", padx=10, pady=5, cursor="hand2",
        ).pack(side="right", padx=(6, 0))

        tk.Button(
            ctrl_frame, text="📊 Sent CSV", command=self.open_sent_csv,
            bg="#333333", fg="white", relief="flat", padx=10, pady=5, cursor="hand2",
        ).pack(side="right")

        log_header = tk.Frame(self.tab_dashboard, bg="#121212")
        log_header.pack(fill="x")
        tk.Label(
            log_header, text="Live Output",
            font=("Segoe UI", 10, "bold"), fg="#BDBDBD", bg="#121212",
        ).pack(side="left")
        tk.Button(
            log_header, text="Clear", command=lambda: self.log_box.delete("1.0", tk.END),
            bg="#2C2C2C", fg="#E0E0E0", relief="flat", font=("Segoe UI", 8), padx=8, cursor="hand2",
        ).pack(side="right")

        self.log_box = scrolledtext.ScrolledText(
            self.tab_dashboard, bg="#0D0D0D", fg="#D4D4D4",
            font=("Consolas", 9), relief="flat", padx=10, pady=10,
        )
        self.log_box.pack(expand=True, fill="both", pady=(6, 0))

    # ---------------- TAB 2: AI & EMAIL (2-COLUMN LAYOUT) ----------------
    def _build_providers_tab(self):
        wrapper = tk.Frame(self.tab_providers, bg="#121212", pady=10)
        wrapper.pack(fill="both", expand=True)

        cols = tk.Frame(wrapper, bg="#121212")
        cols.pack(fill="both", expand=True)

        # Left column: AI Provider
        left = tk.Frame(cols, bg="#1E1E1E", padx=16, pady=14)
        left.pack(side="left", fill="both", expand=True, padx=(0, 8))

        tk.Label(left, text="🤖 AI Provider Settings", font=("Segoe UI", 11, "bold"), fg="#90CAF9", bg="#1E1E1E").pack(anchor="w", pady=(0, 10))

        tk.Label(left, text="AI Provider:", font=("Segoe UI", 9, "bold"), fg="#E0E0E0", bg="#1E1E1E").pack(anchor="w")
        self.ai_provider_combo = ttk.Combobox(left, values=list(AI_PRESETS.keys()), state="readonly")
        self.ai_provider_combo.set(self.config["AI_PROVIDER"])
        self.ai_provider_combo.bind("<<ComboboxSelected>>", self.on_ai_preset_change)
        self.ai_provider_combo.pack(fill="x", pady=(2, 10))

        self.ai_url_entry = self._add_labeled_entry(left, "API Base URL:", self.config["AI_BASE_URL"])
        self.ai_model_entry = self._add_labeled_entry(left, "Model Name:", self.config["AI_MODEL"])
        self.ai_key_entry = self._add_labeled_entry(left, "API Key (leave empty for Ollama):", self.config["AI_API_KEY"], show="*")
        self.ai_delay_entry = self._add_labeled_entry(left, "Delay Between Requests (seconds):", str(self.config["AI_REQUEST_DELAY"]))

        # Right column: Email / SMTP & CV
        right = tk.Frame(cols, bg="#1E1E1E", padx=16, pady=14)
        right.pack(side="left", fill="both", expand=True, padx=(8, 0))

        tk.Label(right, text="📧 Email (SMTP) & CV Settings", font=("Segoe UI", 11, "bold"), fg="#A5D6A7", bg="#1E1E1E").pack(anchor="w", pady=(0, 10))

        tk.Label(right, text="Email Provider Preset:", font=("Segoe UI", 9, "bold"), fg="#E0E0E0", bg="#1E1E1E").pack(anchor="w")
        self.smtp_provider_combo = ttk.Combobox(right, values=list(SMTP_PRESETS.keys()), state="readonly")
        self.smtp_provider_combo.set(self.config["SMTP_PROVIDER"])
        self.smtp_provider_combo.bind("<<ComboboxSelected>>", self.on_smtp_preset_change)
        self.smtp_provider_combo.pack(fill="x", pady=(2, 8))

        self.smtp_host_entry = self._add_labeled_entry(right, "SMTP Host:", self.config["SMTP_HOST"])

        port_sec = tk.Frame(right, bg="#1E1E1E")
        port_sec.pack(fill="x", pady=(0, 8))
        p_box = tk.Frame(port_sec, bg="#1E1E1E")
        p_box.pack(side="left", expand=True, fill="x", padx=(0, 6))
        tk.Label(p_box, text="SMTP Port:", font=("Segoe UI", 9, "bold"), fg="#E0E0E0", bg="#1E1E1E").pack(anchor="w")
        self.smtp_port_entry = tk.Entry(p_box, bg="#2C2C2C", fg="#FFFFFF", insertbackground="white", relief="flat", font=("Segoe UI", 10))
        self.smtp_port_entry.insert(0, str(self.config["SMTP_PORT"]))
        self.smtp_port_entry.pack(fill="x", ipady=4)

        s_box = tk.Frame(port_sec, bg="#1E1E1E")
        s_box.pack(side="left", expand=True, fill="x", padx=(6, 0))
        tk.Label(s_box, text="Security:", font=("Segoe UI", 9, "bold"), fg="#E0E0E0", bg="#1E1E1E").pack(anchor="w")
        self.smtp_sec_combo = ttk.Combobox(s_box, values=["SSL", "STARTTLS"], state="readonly")
        self.smtp_sec_combo.set(self.config["SMTP_SECURITY"])
        self.smtp_sec_combo.pack(fill="x", ipady=2)

        self.email_user_entry = self._add_labeled_entry(right, "Email Address:", self.config["EMAIL_USER"])
        self.email_pass_entry = self._add_labeled_entry(right, "App Password / SMTP Password:", self.config["EMAIL_PASS"], show="*")

        tk.Label(right, text="CV PDF File:", font=("Segoe UI", 9, "bold"), fg="#E0E0E0", bg="#1E1E1E").pack(anchor="w")
        cv_row = tk.Frame(right, bg="#1E1E1E")
        cv_row.pack(fill="x", pady=(2, 8))
        self.cv_path_entry = tk.Entry(cv_row, bg="#2C2C2C", fg="#FFFFFF", insertbackground="white", relief="flat", font=("Segoe UI", 9))
        self.cv_path_entry.insert(0, self.config["CV_PATH"])
        self.cv_path_entry.pack(side="left", expand=True, fill="x", ipady=4, padx=(0, 6))
        tk.Button(cv_row, text="Browse", command=self.browse_cv, bg="#333333", fg="white", relief="flat", padx=10, cursor="hand2").pack(side="right")

        att_max = tk.Frame(right, bg="#1E1E1E")
        att_max.pack(fill="x")
        a_box = tk.Frame(att_max, bg="#1E1E1E")
        a_box.pack(side="left", expand=True, fill="x", padx=(0, 6))
        tk.Label(a_box, text="Attachment Filename:", font=("Segoe UI", 9, "bold"), fg="#E0E0E0", bg="#1E1E1E").pack(anchor="w")
        self.attach_name_entry = tk.Entry(a_box, bg="#2C2C2C", fg="#FFFFFF", insertbackground="white", relief="flat", font=("Segoe UI", 9))
        self.attach_name_entry.insert(0, self.config["ATTACHMENT_NAME"])
        self.attach_name_entry.pack(fill="x", ipady=4)

        m_box = tk.Frame(att_max, bg="#1E1E1E")
        m_box.pack(side="left", padx=(6, 0))
        tk.Label(m_box, text="Max Emails/Run:", font=("Segoe UI", 9, "bold"), fg="#E0E0E0", bg="#1E1E1E").pack(anchor="w")
        self.max_emails_entry = tk.Entry(m_box, width=10, bg="#2C2C2C", fg="#FFFFFF", insertbackground="white", relief="flat", font=("Segoe UI", 9))
        self.max_emails_entry.insert(0, str(self.config["MAX_EMAILS_PER_RUN"]))
        self.max_emails_entry.pack(fill="x", ipady=4)

        # Bottom bar
        bottom = tk.Frame(wrapper, bg="#121212", pady=10)
        bottom.pack(fill="x")

        tk.Checkbutton(
            bottom, text="Show API Key & Password", variable=self.show_secrets_var,
            command=self.toggle_secrets, bg="#121212", fg="#90CAF9",
            selectcolor="#333333", activebackground="#121212", font=("Segoe UI", 9),
        ).pack(side="left")

        tk.Button(
            bottom, text="💾 Save All Settings", command=self.save_all_config,
            bg="#1565C0", fg="white", font=("Segoe UI", 10, "bold"),
            relief="flat", padx=20, pady=7, cursor="hand2",
        ).pack(side="right")

    # ---------------- TAB 3: TARGETS & FILTERS ----------------
    def _build_targets_tab(self):
        container = tk.Frame(self.tab_targets, bg="#121212", pady=10)
        container.pack(fill="both", expand=True)

        top_filters = tk.Frame(container, bg="#1E1E1E", padx=14, pady=12)
        top_filters.pack(fill="x", pady=(0, 10))

        self.locations_entry = self._add_labeled_entry(
            top_filters, "Target Locations (e.g., Remote, UAE, Saudi Arabia, Europe):", self.config["TARGET_LOCATIONS"]
        )
        self.excluded_entry = self._add_labeled_entry(
            top_filters, "Excluded Roles / Specialties (comma-separated):", self.config["EXCLUDED_ROLES"]
        )

        pf_row = tk.Frame(top_filters, bg="#1E1E1E")
        pf_row.pack(fill="x")
        pf_left = tk.Frame(pf_row, bg="#1E1E1E")
        pf_left.pack(side="left", expand=True, fill="x", padx=(0, 10))
        tk.Label(
            pf_left, text="Fast Local Pre-filter Keywords (comma-separated, optional):",
            font=("Segoe UI", 9, "bold"), fg="#E0E0E0", bg="#1E1E1E",
        ).pack(anchor="w")
        self.prefilter_entry = tk.Entry(pf_left, bg="#2C2C2C", fg="#FFFFFF", insertbackground="white", relief="flat", font=("Segoe UI", 9))
        self.prefilter_entry.insert(0, ", ".join(self.config["PREFILTER_KEYWORDS"]))
        self.prefilter_entry.pack(fill="x", ipady=4, pady=(2, 0))

        pf_right = tk.Frame(pf_row, bg="#1E1E1E")
        pf_right.pack(side="right")
        tk.Label(pf_right, text="Min Match Score (%):", font=("Segoe UI", 9, "bold"), fg="#E0E0E0", bg="#1E1E1E").pack(anchor="w")
        self.min_score_entry = tk.Entry(pf_right, width=10, bg="#2C2C2C", fg="#FFFFFF", insertbackground="white", relief="flat", font=("Segoe UI", 9))
        self.min_score_entry.insert(0, str(self.config["MIN_MATCH_SCORE"]))
        self.min_score_entry.pack(fill="x", ipady=4, pady=(2, 0))

        lists_frame = tk.Frame(container, bg="#121212")
        lists_frame.pack(fill="both", expand=True)

        hr_col = tk.Frame(lists_frame, bg="#121212")
        hr_col.pack(side="left", fill="both", expand=True, padx=(0, 6))
        tk.Label(hr_col, text="HR / Recruiter Profile URLs (one per line):", font=("Segoe UI", 9, "bold"), fg="#E0E0E0", bg="#121212").pack(anchor="w", pady=(0, 4))
        self.hr_text = scrolledtext.ScrolledText(hr_col, height=10, bg="#1E1E1E", fg="#FFFFFF", insertbackground="white", font=("Consolas", 9), relief="flat", padx=8, pady=8)
        self.hr_text.insert("1.0", "\n".join(self.config["HR_PROFILES"]))
        self.hr_text.pack(fill="both", expand=True)

        kw_col = tk.Frame(lists_frame, bg="#121212")
        kw_col.pack(side="left", fill="both", expand=True, padx=(6, 0))
        tk.Label(kw_col, text="LinkedIn Search Keywords (one per line):", font=("Segoe UI", 9, "bold"), fg="#E0E0E0", bg="#121212").pack(anchor="w", pady=(0, 4))
        self.kw_text = scrolledtext.ScrolledText(kw_col, height=10, bg="#1E1E1E", fg="#FFFFFF", insertbackground="white", font=("Consolas", 9), relief="flat", padx=8, pady=8)
        self.kw_text.insert("1.0", "\n".join(self.config["KEYWORDS"]))
        self.kw_text.pack(fill="both", expand=True)

        tk.Button(
            container, text="💾 Save Targets & Filters", command=self.save_all_config,
            bg="#1565C0", fg="white", font=("Segoe UI", 10, "bold"),
            relief="flat", padx=18, pady=7, cursor="hand2",
        ).pack(anchor="e", pady=(10, 0))

    # ---------------- TAB 4: PROFILE & SIGNATURE ----------------
    def _build_profile_tab(self):
        container = tk.Frame(self.tab_profile, bg="#121212", pady=10)
        container.pack(fill="both", expand=True)

        tk.Label(container, text="Candidate Profile (Skills, Certifications, Target Roles):", font=("Segoe UI", 10, "bold"), fg="#E0E0E0", bg="#121212").pack(anchor="w", pady=(0, 4))
        self.profile_text = scrolledtext.ScrolledText(container, height=14, bg="#1E1E1E", fg="#FFFFFF", insertbackground="white", font=("Consolas", 9), relief="flat", padx=10, pady=8)
        self.profile_text.insert("1.0", self.config["MY_PROFILE"])
        self.profile_text.pack(fill="both", expand=True, pady=(0, 12))

        tk.Label(container, text="Email Signature (Appended to every email):", font=("Segoe UI", 10, "bold"), fg="#E0E0E0", bg="#121212").pack(anchor="w", pady=(0, 4))
        self.signature_text = scrolledtext.ScrolledText(container, height=6, bg="#1E1E1E", fg="#FFFFFF", insertbackground="white", font=("Consolas", 9), relief="flat", padx=10, pady=8)
        self.signature_text.insert("1.0", self.config["EMAIL_SIGNATURE"])
        self.signature_text.pack(fill="x", pady=(0, 12))

        tk.Button(
            container, text="💾 Save Profile & Signature", command=self.save_all_config,
            bg="#1565C0", fg="white", font=("Segoe UI", 10, "bold"),
            relief="flat", padx=18, pady=7, cursor="hand2",
        ).pack(anchor="e")

    # ---------------- TAB 5: AUTO-SCHEDULE (WINDOWS TASK SCHEDULER) ----------------
    def _build_schedule_tab(self):
        container = tk.Frame(self.tab_schedule, bg="#121212", pady=12)
        container.pack(fill="both", expand=True)

        # Status card
        status_card = tk.Frame(container, bg="#1E1E1E", padx=18, pady=14)
        status_card.pack(fill="x", pady=(0, 12))

        top_row = tk.Frame(status_card, bg="#1E1E1E")
        top_row.pack(fill="x")

        tk.Label(
            top_row, text="⏰ Windows Task Scheduler (Background Auto-Run)",
            font=("Segoe UI", 12, "bold"), fg="#90CAF9", bg="#1E1E1E",
        ).pack(side="left")

        self.sched_status_label = tk.Label(
            top_row, text="● Checking...",
            font=("Segoe UI", 10, "bold"), fg="#9E9E9E", bg="#1E1E1E",
        )
        self.sched_status_label.pack(side="right")

        self.sched_details_label = tk.Label(
            status_card, text="Task Name: OpenJobAgent_Auto",
            font=("Segoe UI", 9), fg="#BDBDBD", bg="#1E1E1E", justify="left", anchor="w",
        )
        self.sched_details_label.pack(fill="x", pady=(8, 0))

        # Configuration card
        cfg_card = tk.Frame(container, bg="#1E1E1E", padx=18, pady=16)
        cfg_card.pack(fill="x", pady=(0, 12))

        tk.Label(
            cfg_card, text="Schedule Settings",
            font=("Segoe UI", 11, "bold"), fg="#FFFFFF", bg="#1E1E1E",
        ).pack(anchor="w", pady=(0, 10))

        row = tk.Frame(cfg_card, bg="#1E1E1E")
        row.pack(fill="x", pady=(0, 12))

        # Frequency
        f_box = tk.Frame(row, bg="#1E1E1E")
        f_box.pack(side="left", expand=True, fill="x", padx=(0, 10))
        tk.Label(f_box, text="Run Frequency:", font=("Segoe UI", 9, "bold"), fg="#E0E0E0", bg="#1E1E1E").pack(anchor="w")
        self.sched_type_combo = ttk.Combobox(f_box, values=["Daily", "Every N Hours"], state="readonly")
        self.sched_type_combo.set(self.config.get("SCHEDULE_TYPE", "Daily"))
        self.sched_type_combo.bind("<<ComboboxSelected>>", self._on_sched_type_change)
        self.sched_type_combo.pack(fill="x", pady=(4, 0), ipady=2)

        # Start Time
        t_box = tk.Frame(row, bg="#1E1E1E")
        t_box.pack(side="left", expand=True, fill="x", padx=(0, 10))
        tk.Label(t_box, text="Start Time (24h HH:MM):", font=("Segoe UI", 9, "bold"), fg="#E0E0E0", bg="#1E1E1E").pack(anchor="w")
        self.sched_time_entry = tk.Entry(t_box, bg="#2C2C2C", fg="#FFFFFF", insertbackground="white", relief="flat", font=("Segoe UI", 10))
        self.sched_time_entry.insert(0, str(self.config.get("SCHEDULE_TIME", "09:00")))
        self.sched_time_entry.pack(fill="x", pady=(4, 0), ipady=4)

        # Interval hours
        h_box = tk.Frame(row, bg="#1E1E1E")
        h_box.pack(side="left", expand=True, fill="x")
        tk.Label(h_box, text="Repeat Every (Hours):", font=("Segoe UI", 9, "bold"), fg="#E0E0E0", bg="#1E1E1E").pack(anchor="w")
        self.sched_hours_combo = ttk.Combobox(h_box, values=["2", "3", "4", "6", "8", "12"], state="readonly")
        self.sched_hours_combo.set(str(self.config.get("SCHEDULE_HOURS", 6)))
        self.sched_hours_combo.pack(fill="x", pady=(4, 0), ipady=2)

        self._on_sched_type_change()

        # Buttons
        btn_row = tk.Frame(cfg_card, bg="#1E1E1E")
        btn_row.pack(fill="x", pady=(6, 0))

        self.sched_enable_btn = tk.Button(
            btn_row, text="✅ Enable / Update Schedule", command=self.enable_schedule,
            bg="#2E7D32", fg="white", font=("Segoe UI", 10, "bold"),
            relief="flat", padx=16, pady=7, cursor="hand2",
        )
        self.sched_enable_btn.pack(side="left", padx=(0, 10))

        self.sched_disable_btn = tk.Button(
            btn_row, text="🗑 Disable / Remove Schedule", command=self.disable_schedule,
            bg="#C62828", fg="white", font=("Segoe UI", 10, "bold"),
            relief="flat", padx=16, pady=7, cursor="hand2",
        )
        self.sched_disable_btn.pack(side="left", padx=(0, 10))

        tk.Button(
            btn_row, text="🔄 Refresh Status", command=self.refresh_schedule_status,
            bg="#333333", fg="white", font=("Segoe UI", 9),
            relief="flat", padx=12, pady=7, cursor="hand2",
        ).pack(side="right")

        # Tips card
        tips_card = tk.Frame(container, bg="#1A1A1A", padx=18, pady=14)
        tips_card.pack(fill="x")

        tk.Label(
            tips_card, text="💡 Tips for Reliable Background Runs",
            font=("Segoe UI", 10, "bold"), fg="#A5D6A7", bg="#1A1A1A",
        ).pack(anchor="w", pady=(0, 6))

        tips_text = (
            "1. Run the bot manually at least ONCE first (with HEADLESS_MODE unchecked) so you can log in to LinkedIn.\n"
            "2. Enable HEADLESS_MODE in the Dashboard so scheduled runs execute silently in the background.\n"
            "3. Scheduled runs use pythonw.exe (no black console window) and respect your saved config.json settings.\n"
            "4. Keep your PC awake at the scheduled time, or open Windows Task Scheduler to enable 'Run as soon as possible after a scheduled start is missed'."
        )
        tk.Label(
            tips_card, text=tips_text,
            font=("Segoe UI", 9), fg="#BDBDBD", bg="#1A1A1A", justify="left", anchor="w",
        ).pack(fill="x")

    def _on_sched_type_change(self, _event=None):
        if self.sched_type_combo.get() == "Daily":
            self.sched_hours_combo.config(state="disabled")
        else:
            self.sched_hours_combo.config(state="readonly")

    def _get_silent_python_exe(self):
        venv_pythonw = os.path.join(BASE_DIR, ".venv", "Scripts", "pythonw.exe")
        if os.path.exists(venv_pythonw):
            return venv_pythonw
        current_pythonw = sys.executable.replace("python.exe", "pythonw.exe")
        if os.path.exists(current_pythonw):
            return current_pythonw
        return sys.executable

    def refresh_schedule_status(self):
        if os.name != "nt":
            self.sched_status_label.config(text="● Windows Only", fg="#FFB74D")
            self.sched_details_label.config(text="Automatic scheduling via Task Scheduler is only available on Windows.")
            self.sched_enable_btn.config(state="disabled")
            self.sched_disable_btn.config(state="disabled")
            return

        try:
            res = subprocess.run(
                ["schtasks", "/query", "/tn", TASK_NAME, "/fo", "LIST"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            if res.returncode == 0:
                next_run = "Unknown"
                status = "Ready"
                for line in res.stdout.splitlines():
                    low = line.lower()
                    if "next run time" in low and ":" in line:
                        next_run = line.split(":", 1)[1].strip()
                    elif low.startswith("status") and ":" in line:
                        status = line.split(":", 1)[1].strip()
                self.sched_status_label.config(text="● Scheduled (Active)", fg="#4CAF50")
                self.sched_details_label.config(
                    text=f"Task Name: {TASK_NAME}  |  Status: {status}  |  Next Run: {next_run}"
                )
            else:
                self.sched_status_label.config(text="● Not Scheduled", fg="#9E9E9E")
                self.sched_details_label.config(
                    text=f"Task '{TASK_NAME}' is not currently scheduled. Configure a time below and click Enable."
                )
        except Exception as e:
            self.sched_status_label.config(text="● Error Checking", fg="#EF5350")
            self.sched_details_label.config(text=f"Could not query Task Scheduler: {e}")

    def enable_schedule(self):
        if os.name != "nt":
            messagebox.showinfo("Windows Only", "Task Scheduler is only supported on Windows.")
            return

        run_time = self.sched_time_entry.get().strip()
        if not re.match(r"^(?:[01]\d|2[0-3]):[0-5]\d$", run_time):
            messagebox.showerror("Invalid Time", "Enter a valid 24-hour time in HH:MM format (e.g. 09:00 or 14:30).")
            return

        if not self.headless_var.get():
            enable_hl = messagebox.askyesno(
                "Enable Headless Mode?",
                "HEADLESS_MODE is currently OFF. For background scheduled runs, HEADLESS_MODE is recommended.\n\n"
                "Enable HEADLESS_MODE automatically now? (Make sure you already logged into LinkedIn once.)",
            )
            if enable_hl:
                self.headless_var.set(True)

        if not self.save_all_config(show_popup=False):
            return

        if getattr(sys, "frozen", False):
            task_cmd = f'"{sys.executable}" --run-bot'
        else:
            py_exe = self._get_silent_python_exe()
            task_cmd = f'"{py_exe}" "{SCRIPT_PATH}"'

        sched_type = self.sched_type_combo.get()
        if sched_type == "Daily":
            cmd = ["schtasks", "/create", "/tn", TASK_NAME, "/tr", task_cmd, "/sc", "DAILY", "/st", run_time, "/f"]
        else:
            hours = self.sched_hours_combo.get().strip()
            cmd = ["schtasks", "/create", "/tn", TASK_NAME, "/tr", task_cmd, "/sc", "HOURLY", "/mo", hours, "/st", run_time, "/f"]

        try:
            res = subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            if res.returncode == 0:
                self.append_log(f"[SCHEDULE] Enabled '{TASK_NAME}' ({sched_type} starting at {run_time}).\n")
                self.refresh_schedule_status()
                messagebox.showinfo("Schedule Enabled", f"Task '{TASK_NAME}' has been scheduled successfully!")
            else:
                err = (res.stderr or res.stdout).strip()
                messagebox.showerror("Schedule Failed", f"Windows Task Scheduler returned an error:\n\n{err}")
        except Exception as e:
            messagebox.showerror("Schedule Error", str(e))

    def disable_schedule(self):
        if os.name != "nt":
            return
        try:
            res = subprocess.run(
                ["schtasks", "/delete", "/tn", TASK_NAME, "/f"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            if res.returncode == 0:
                self.append_log(f"[SCHEDULE] Removed task '{TASK_NAME}'.\n")
                self.refresh_schedule_status()
                messagebox.showinfo("Schedule Removed", f"Task '{TASK_NAME}' has been disabled and removed.")
            else:
                self.refresh_schedule_status()
                messagebox.showinfo("Not Found", f"Task '{TASK_NAME}' was not scheduled.")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    # ---------------- PRESETS & HELPERS ----------------
    def on_ai_preset_change(self, _event=None):
        provider = self.ai_provider_combo.get()
        url, model = AI_PRESETS.get(provider, ("", ""))
        self.ai_url_entry.delete(0, tk.END)
        self.ai_url_entry.insert(0, url)
        self.ai_model_entry.delete(0, tk.END)
        self.ai_model_entry.insert(0, model)

    def on_smtp_preset_change(self, _event=None):
        provider = self.smtp_provider_combo.get()
        host, port, sec = SMTP_PRESETS.get(provider, ("", 587, "STARTTLS"))
        self.smtp_host_entry.delete(0, tk.END)
        self.smtp_host_entry.insert(0, host)
        self.smtp_port_entry.delete(0, tk.END)
        self.smtp_port_entry.insert(0, str(port))
        self.smtp_sec_combo.set(sec)

    def _add_labeled_entry(self, parent, label_text, initial_value, show=""):
        tk.Label(parent, text=label_text, font=("Segoe UI", 9, "bold"), fg="#E0E0E0", bg="#1E1E1E").pack(anchor="w", pady=(2, 2))
        entry = tk.Entry(parent, bg="#2C2C2C", fg="#FFFFFF", insertbackground="white", relief="flat", font=("Segoe UI", 9), show=show)
        entry.insert(0, initial_value)
        entry.pack(fill="x", ipady=4, pady=(0, 8))
        return entry

    def toggle_secrets(self):
        char = "" if self.show_secrets_var.get() else "*"
        self.ai_key_entry.config(show=char)
        self.email_pass_entry.config(show=char)

    def browse_cv(self):
        path = filedialog.askopenfilename(title="Select CV PDF", initialdir=BASE_DIR, filetypes=[("PDF Files", "*.pdf")])
        if path:
            self.cv_path_entry.delete(0, tk.END)
            self.cv_path_entry.insert(0, path)

    def open_folder(self):
        if os.name == "nt":
            os.startfile(BASE_DIR)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", BASE_DIR])

    def open_sent_csv(self):
        if not os.path.exists(SENT_CSV):
            messagebox.showinfo("Not Found", "sent_emails.csv has not been created yet.")
            return
        if os.name == "nt":
            os.startfile(SENT_CSV)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", SENT_CSV])

    def _make_stat_card(self, parent, title, value, accent):
        card = tk.Frame(parent, bg="#1E1E1E", pady=10, padx=14)
        tk.Label(card, text=title, font=("Segoe UI", 9), fg="#9E9E9E", bg="#1E1E1E").pack(anchor="w")
        val_label = tk.Label(card, text=value, font=("Segoe UI", 18, "bold"), fg=accent, bg="#1E1E1E")
        val_label.pack(anchor="w")
        card.val_label = val_label
        return card

    def append_log(self, text):
        self.log_box.insert(tk.END, text)
        self.log_box.see(tk.END)

    def refresh_stats(self):
        self.sent_card.val_label.config(text=str(self._count_csv_rows(SENT_CSV)))
        self.seen_card.val_label.config(text=str(self._count_csv_rows(SEEN_CSV)))

    def _count_csv_rows(self, path):
        if not os.path.exists(path):
            return 0
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            rows = [r for r in csv.reader(f) if r]
            return max(0, len(rows) - 1) if rows and rows[0][0] in ("Email", "PostHash") else len(rows)

    def load_recent_log(self):
        if not os.path.exists(LOG_FILE):
            return
        with open(LOG_FILE, "r", encoding="utf-8", errors="ignore") as f:
            self.append_log("".join(f.readlines()[-40:]))

    def start_bot(self):
        if self.process and self.process.poll() is None:
            return
        if not self.save_all_config(show_popup=False):
            return
        if self.config["AI_PROVIDER"] != "Ollama (Local / Free)" and not self.config["AI_API_KEY"]:
            messagebox.showwarning("Missing API Key", "Enter your AI API Key in 'AI & Email (SMTP)' first.")
            self.notebook.select(self.tab_providers)
            return
        if not self.config["EMAIL_USER"] or not self.config["EMAIL_PASS"]:
            messagebox.showwarning("Missing Email Credentials", "Enter your Email & Password in 'AI & Email (SMTP)' first.")
            self.notebook.select(self.tab_providers)
            return

        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.status_label.config(text="● Running...", fg="#4CAF50")
        self.append_log("\n========== Run Started ==========\n")
        threading.Thread(target=self._run_process, daemon=True).start()

    def _run_process(self):
        creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUNBUFFERED"] = "1"
        if getattr(sys, "frozen", False):
            cmd = [sys.executable, "--run-bot"]
        else:
            python_exe = sys.executable.replace("pythonw.exe", "python.exe")
            cmd = [python_exe, "-u", SCRIPT_PATH]

        try:
            self.process = subprocess.Popen(
                cmd,
                cwd=BASE_DIR,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=creation_flags,
            )
            for line in self.process.stdout:
                self.root.after(0, self.append_log, line)
                if any(tag in line for tag in ("[MATCH", "[IGNORED", "[PREFILTER SKIP]", "[DONE]")):
                    self.root.after(0, self.refresh_stats)
            self.process.wait()
        except Exception as e:
            self.root.after(0, self.append_log, f"[GUI ERROR] {e}\n")
        finally:
            self.root.after(0, self._on_process_end)

    def _on_process_end(self):
        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        self.status_label.config(text="● Idle", fg="#9E9E9E")
        self.refresh_stats()

    def _kill_process_tree(self):
        if self.process and self.process.poll() is None:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(self.process.pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            else:
                self.process.terminate()

    def stop_bot(self):
        if self.process and self.process.poll() is None:
            self._kill_process_tree()
            self.append_log("\n[GUI] Bot and browser stopped by user.\n")
            self._on_process_end()

    def on_close(self):
        if self.process and self.process.poll() is None:
            if not messagebox.askyesno("Bot is Running", "Stop the running bot and exit?"):
                return
            self._kill_process_tree()
        self.root.destroy()


if __name__ == "__main__":
    if "--run-bot" in sys.argv:
        import job_agent
        job_agent.main()
        sys.exit(0)
    root = tk.Tk()
    app = OpenJobAgentGUI(root)
    root.mainloop()