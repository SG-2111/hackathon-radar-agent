# Hackathon Radar Agent

> Autonomous AI agent that monitors your inbox, finds hackathons, and never lets you miss a deadline.

**Track:** Taskmaster – Build a Complete Workflow, Not Just a Chatbot

---

## Demo

**Live Demo Video:** [https://youtu.be/cjbfdSLjIoE](#)

---

## Inspiration

Hackathons are integral in a CS student's life — they offer a unique experience that is difficult to replicate elsewhere.

Whenever I look for hackathon-related emails in my inbox, I am met with a cluttered mess of club meetings, general announcements, newsletters, and spam. Critical deadlines get buried, and opportunities slip away.

I was manually scanning **20+ emails per day** just to find relevant opportunities. This was tedious, time-consuming, and easy to get wrong.

This frustration inspired me to build **Hackathon Radar Agent**, an autonomous AI agent that handles the entire workflow for me — from finding hackathon announcements to tracking deadlines — so I never miss a hackathon opportunity again.

---

## What It Does

Hackathon Radar Agent is an **autonomous, event-driven AI agent** that transforms a cluttered college inbox into a personalized hackathon opportunity pipeline.

The agent:

1. Fetches unread emails from Gmail using the Gmail API.
2. Classifies emails using Gemini Flash into categories such as:

   * Hackathon
   * Meeting
   * Deadline
   * Junk
3. Extracts structured event information including:

   * Hackathon name
   * Registration deadline
   * Prize
   * Registration URL
4. Processes PDF and image attachments using multimodal AI, eliminating the need for a separate OCR pipeline.
5. Stores processed opportunities in Firestore for persistent state management.
6. Uses fuzzy matching to intelligently detect duplicate hackathons even when their names vary.
7. Assigns each opportunity a priority score from **1–10** based on factors such as deadline urgency and prize value.
8. Sends real-time Discord notifications for relevant opportunities.
9. Creates Google Calendar reminders two days before registration deadlines.
10. Detects deadline changes and alerts the user when an existing opportunity is updated.
11. Maintains structured JSON logs with trace IDs for complete observability.

The result is a complete workflow that turns an otherwise overwhelming inbox into an actionable list of hackathon opportunities.

---

## How It was Built

Hackathon Radar Agent was built using **Gemini 3.6 Flash via the Gemini API** for email classification and structured information extraction.

The core technology stack is:

| Category         | Technology                         |
| ---------------- | ---------------------------------- |
| Language         | Python 3.11                        |
| Backend          | FastAPI, Uvicorn                   |
| AI Model         | Gemini 3.6 Flash                   |
| AI Framework     | Google GenAI SDK                   |
| Database / State | Google Firestore                   |
| Email            | Gmail API                          |
| Calendar         | Google Calendar API                |
| Notifications    | Discord Webhooks                   |
| Authentication   | OAuth 2.0, Service Account         |
| Date Processing  | dateparser                         |
| Deduplication    | difflib / SequenceMatcher          |
| Deployment       | Google Cloud Run                   |
| Observability    | Structured JSON Logging, Trace IDs |

The system follows a modular architecture with clear separation between:

```text
Email Fetching
      ↓
Classification
      ↓
Information Extraction
      ↓
Validation
      ↓
Deduplication
      ↓
Priority Scoring
      ↓
Notifications
      ↓
Calendar Reminders
```

Firestore is used to maintain persistent state and prevent the same opportunity from being processed repeatedly.

---

## Architecture

```text
                    Gmail Inbox
                         |
                         v
                  Gmail API Fetch
                         |
                         v
                Gemini 3.6 Flash
                 /             \
                /               \
       Classification       Extraction
                \               /
                 \             /
                  v           v
                 Structured Event
                         |
                         v
                  Data Validation
                         |
                         v
                  Deduplication
                 (Firestore + Fuzzy
                    Matching)
                         |
                         v
                  Priority Scoring
                       (1-10)
                         |
                +--------+--------+
                |                 |
                v                 v
         Discord Alerts    Google Calendar
                              Reminders
```

---


## Features

* Multimodal email and attachment processing
* Fuzzy deduplication
* Priority scoring from 1–10
* Deadline change detection
* Automated Discord notifications
* Google Calendar reminders
* Persistent Firestore state
* Structured logging with trace IDs
* Health monitoring through a dedicated endpoint
* Graceful handling of missing or unsupported information
* Error handling across the workflow

The project is also designed to run within Google Cloud's available free-tier resources for the expected hackathon-scale workload.

Most importantly, it satisfies the core technology requirements of the project:

* Gemini API
* Google GenAI SDK
* Google Cloud Firestore

---

## What I Learnt

### Gemini Flash Is Surprisingly Capable

Gemini Flash performed well for classification and structured information extraction while being significantly more lightweight than larger models for this use case.

### Multimodal AI Simplifies Document Processing

Being able to process PDFs and images directly reduces the need to build and maintain separate OCR pipelines.

### Firestore Makes State Management Simple

Firestore's document existence checks made it straightforward to determine whether an opportunity had already been processed.

### Fuzzy Matching Matters in Real-World Data

Real-world data rarely follows exact naming conventions. Fuzzy matching proved useful for catching variations in hackathon names that exact matching would miss.

### Cost Optimization Is Possible

Using serverless infrastructure such as Cloud Run with `min-instances=0`, together with Firestore's free-tier resources, makes it possible to run a lightweight automation workflow at effectively no cost for my expected usage.

### IAM and Permissions Are Critical

One of the biggest lessons from deploying the project was that cloud development is not only about writing application code. Authentication, IAM roles, service accounts, and API permissions are equally important parts of building a reliable cloud application.

---

## Edge Cases Handled

| Edge Case                 | How It Is Handled                                      |
| ------------------------- | ------------------------------------------------------ |
| Missing deadline          | Fallback parsing using `dateparser`                    |
| Name variations           | Fuzzy matching with `SequenceMatcher`                  |
| Duplicate emails          | Firestore document existence checks                    |
| Duplicate hackathons      | Fuzzy similarity matching                              |
| Deadline changes          | Existing records are compared and updated              |
| Low-confidence extraction | Event is skipped instead of generating unreliable data |
| Unsupported attachments   | Gracefully skipped                                     |
| No unread emails          | Returns a `no_emails` status                           |
| Missing information       | Fallback extraction and validation                     |
| Processing errors         | Structured error logging                               |

---

## Observability

Hackathon Radar Agent includes structured logging throughout the workflow.

Each execution can be associated with a trace ID, making it easier to follow a request from email ingestion through classification, extraction, storage, and notification.

Example:

```json
{
  "trace_id": "abc123",
  "status": "success",
  "emails_processed": 12,
  "hackathons_found": 3
}
```

A dedicated `/health` endpoint is also provided to verify that the service is running correctly.

---

## API Endpoints

| Endpoint  | Method | Description                                 |
| --------- | ------ | ------------------------------------------- |
| `/`       | GET    | Returns service information                 |
| `/run`    | POST   | Triggers the agent to process unread emails |
| `/health` | GET    | Returns service health information          |

---

## Quick Start

### 1. Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/hackathon-radar-agent.git
cd hackathon-radar-agent
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Set Up Credentials

Enable the following APIs in Google Cloud:

* Gmail API
* Google Calendar API
* Firestore API

Create an OAuth 2.0 Client ID for Gmail and download the credentials file.

Save it as:

```text
credentials.json
```

Create a Google Cloud Service Account for Firestore access and download the service-account key.

Save it as:

```text
service-account.json
```

Obtain a Gemini API key through Google AI Studio.

### 4. Configure Environment Variables

Create a `.env` file:

```bash
cp .env.example .env
```

Configure the required values:

```env
GEMINI_API_KEY=your_gemini_api_key
DISCORD_WEBHOOK_URL=your_discord_webhook_url
GOOGLE_APPLICATION_CREDENTIALS=service-account.json
```

Do not commit credentials or API keys to the repository.

### 5. Run Locally

Run the agent directly:

```bash
python agent.py
```

Or start the FastAPI server:

```bash
uvicorn agent:app --host 0.0.0.0 --port 8080
```

### 6. Test the API

Trigger the agent:

```bash
curl -X POST http://localhost:8080/run
```

Check the service:

```bash
curl http://localhost:8080/
```

Check its health:

```bash
curl http://localhost:8080/health
```

---

## Deployment to Google Cloud Run

### Build the Container

```bash
gcloud builds submit \
  --tag gcr.io/YOUR_PROJECT_ID/hackathon-radar
```

### Deploy

```bash
gcloud run deploy hackathon-radar \
  --image gcr.io/YOUR_PROJECT_ID/hackathon-radar \
  --platform managed \
  --region us-central1 \
  --min-instances 0 \
  --max-instances 1 \
  --set-env-vars "GEMINI_API_KEY=YOUR_KEY,DISCORD_WEBHOOK_URL=YOUR_URL" \
  --allow-unauthenticated
```

Cloud Run will provide a service URL after deployment.

---

## Cost

The project is designed around a lightweight, hackathon-scale workload and uses Google Cloud's available free-tier resources.

| Service           |       Free Tier / Allowance | Expected Usage |
| ----------------- | --------------------------: | -------------: |
| Cloud Run         |           2M requests/month | ~1.5K requests |
| Firestore         | 1 GB storage, 50K reads/day |  ~50 documents |
| Gemini API        |         60 requests/minute* |   ~10 requests |
| **Expected Cost** |                             |      **$0.00** |

*Actual quotas, limits, and pricing may vary.

---

## What's Next for Hackathon Radar Agent

### Short Term

I am planning to add:

* WhatsApp integration as an alternative notification channel
* Slack integration
* Email preview links in Discord alerts for faster access
* Automatic replies to organizers expressing interest
* Improved priority scoring
* ML-based relevance prediction
* A web dashboard with sorting and filtering
* Google Gemma as an alternative model when needed

### Long Term

The longer-term vision is to turn Hackathon Radar into a complete **personal hackathon opportunity assistant**.

Potential additions include:

* Automatic application form filling using portfolio data
* Mentor matching with previous hackathon winners
* SMS reminders for critical deadlines
* Multi-inbox support
* Personalized hackathon recommendations
* Opportunity tracking and analytics
* Application status tracking

The ultimate goal is to move from simply **finding hackathons** to helping users manage the entire hackathon journey — from discovery to application.

---

## Why This Is More Than a Chatbot

Hackathon Radar Agent is designed as a complete autonomous workflow rather than a conversational interface.

A traditional chatbot might require the user to ask:

```text
"Find hackathons in my emails."
```

Hackathon Radar instead performs the workflow automatically:

```text
Monitor
   |
   v
Understand
   |
   v
Extract
   |
   v
Validate
   |
   v
Deduplicate
   |
   v
Prioritize
   |
   v
Notify
   |
   v
Remind
```

The user does not need to repeatedly search their inbox, identify relevant announcements, track deadlines, or manually create reminders.

The agent handles the repetitive work and surfaces only the opportunities that matter.

---

## Security

Never commit sensitive credentials to the repository.

The following files should remain private:

```text
.env
credentials.json
service-account.json
token.json
```

Recommended `.gitignore` entries:

```gitignore
.env
credentials.json
service-account.json
token.json
__pycache__/
*.pyc
```

For production deployments, sensitive credentials should be managed using secure secret-management mechanisms rather than being hardcoded into the application.

---

## Project Structure

```text
hackathon-radar-agent/
|
├── agent.py
├── requirements.txt
├── Dockerfile
├── .env.example
├── .gitignore
├── README.md

```

The `credentials.json` and `service-account.json` files should not be committed to Git.

---

## License

This project is licensed under the **MIT License**.

---

## Acknowledgments

Built for the **All Things Agentic Hackathon**.

Built with:

* Google Gemini API
* Google GenAI SDK
* Google Cloud Firestore
* Google Cloud Run
* Gmail API
* Google Calendar API
* Discord Webhooks

---

## Hackathon Radar Agent

**Your inbox is full of opportunities. Hackathon Radar makes sure you don't miss them.**
