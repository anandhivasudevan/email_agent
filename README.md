# 📌 AI-Powered Email Auto-Reply Agent with Smart Filtering

An intelligent email automation system that reads, understands, and responds to important emails while filtering out irrelevant messages such as notifications, spam, advertisements, and “do not reply” emails.

This project integrates with Gmail using Google Cloud credentials and APIs to monitor incoming emails in real time. It applies smart filtering logic to ignore automated and low-priority messages, ensuring that only meaningful human emails are processed.

For generating responses, the system leverages the Gemini API to produce short, polite, and context-aware replies automatically.

---

## 🚀 Features

- 📩 Automatic email reading and replying  
- 🧠 AI-powered response generation  
- 🚫 Smart filtering (spam, ads, notifications, no-reply emails)  
- ⚡ Real-time email monitoring  
- 🔒 Secure configuration using environment variables  

---

## ⚙️ How It Works

1. Connects to Gmail using IMAP / API  
2. Fetches unread emails  
3. Filters out irrelevant messages  
4. Sends valid emails to Gemini API  
5. Generates a professional reply  
6. Sends the response automatically  

---

## 🛠️ Tech Stack

- Python  
- Gmail API / IMAP  
- Google Cloud Console  
- Gemini API  

---

## 📋 Requirements

> ⚠️ IMPORTANT: You must use your own credentials. This repository does NOT include any API keys or authentication files.

### 1. Gmail Setup
- Enable IMAP in your Gmail account  
- Generate an **App Password** (recommended)

### 2. Google Cloud Setup
- Create a project in Google Cloud Console  
- Enable Gmail API  
- Download your `credentials.json`

### 3. Gemini API Key
- Generate your own Gemini API key  
- Do NOT share it publicly  

---

## 🔐 Environment Setup

Create a `.env` file in your project root:

```env
EMAIL=your_email@gmail.com
APP_PASSWORD=your_app_password
GEMINI_API_KEY=your_gemini_api_key
