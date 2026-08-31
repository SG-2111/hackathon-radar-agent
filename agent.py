import os
import json
import datetime
import pickle
import base64
import re
import uuid
from typing import List, Dict, Optional

import requests
from fastapi import FastAPI

# Google Auth & APIs
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from google.cloud import firestore
from google.oauth2 import service_account

# Gemini GenAI SDK 
from google import genai

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

# ---------- ENHANCEMENT IMPORTS ----------
from difflib import SequenceMatcher
import dateparser

# ---------- CONFIGURATION ----------
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
DISCORD_WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", "")
GOOGLE_CALENDAR_ID = os.environ.get("GOOGLE_CALENDAR_ID", "primary")
GMAIL_SCOPES = ['https://www.googleapis.com/auth/gmail.readonly', 'https://www.googleapis.com/auth/calendar']

# Initialize Gemini client (GenAI SDK)
genai_client = genai.Client(api_key=GEMINI_API_KEY)

# Initialize Firestore with Service Account
try:
    creds = service_account.Credentials.from_service_account_file('service-account.json')
    db = firestore.Client(credentials=creds)
    print("✅ Firestore connected with service account")
except:
    db = firestore.Client()
    print("✅ Firestore connected with default credentials")

# ---------- LOGGING ----------
class AgentLogger:
    def __init__(self):
        self.run_id = str(uuid.uuid4())[:8]
        self.steps = []
    
    def log_step(self, step_name: str, data: Dict, confidence: Optional[float] = None):
        entry = {
            "run_id": self.run_id,
            "timestamp": datetime.datetime.now().isoformat(),
            "step": step_name,
            "data": data,
            "confidence": confidence
        }
        self.steps.append(entry)
        print(json.dumps(entry))
        return self
    
    def log_final(self, result: Dict):
        print(json.dumps({
            "run_id": self.run_id,
            "final_result": result,
            "total_steps": len(self.steps)
        }))

# ---------- GMAIL API ----------
def get_gmail_service():
    creds = None
    if os.path.exists('token.pickle'):
        with open('token.pickle', 'rb') as token:
            creds = pickle.load(token)
    
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', GMAIL_SCOPES)
            creds = flow.run_local_server(port=0)
        with open('token.pickle', 'wb') as token:
            pickle.dump(creds, token)
    
    return build('gmail', 'v1', credentials=creds)

def fetch_unread_emails(max_results: int = 3) -> List[Dict]:
    service = get_gmail_service()
    query = 'is:unread AND (hackathon OR hack OR competition OR challenge OR prize OR deadline)'
    result = service.users().messages().list(userId='me', q=query, maxResults=max_results).execute()
    
    messages = result.get('messages', [])
    emails = []
    
    for msg in messages:
        msg_data = service.users().messages().get(userId='me', id=msg['id'], format='full').execute()
        
        headers = msg_data['payload'].get('headers', [])
        subject = next((h['value'] for h in headers if h['name'] == 'Subject'), 'No Subject')
        from_addr = next((h['value'] for h in headers if h['name'] == 'From'), 'Unknown')
        
        body = ""
        if 'parts' in msg_data['payload']:
            for part in msg_data['payload']['parts']:
                if part['mimeType'] == 'text/plain':
                    data = part['body'].get('data', '')
                    if data:
                        body = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
                        break
        else:
            data = msg_data['payload']['body'].get('data', '')
            if data:
                body = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
        
        attachments = []
        if 'parts' in msg_data['payload']:
            for part in msg_data['payload']['parts']:
                if part.get('filename') and part['filename'].lower().endswith(('.pdf', '.jpg', '.jpeg', '.png', '.gif')):
                    att_id = part['body'].get('attachmentId')
                    if att_id:
                        att = service.users().messages().attachments().get(
                            userId='me', messageId=msg['id'], id=att_id
                        ).execute()
                        att_data = base64.urlsafe_b64decode(att['data'])
                        attachments.append({
                            'filename': part['filename'],
                            'data': att_data
                        })
        
        emails.append({
            'id': msg['id'],
            'subject': subject,
            'from': from_addr,
            'body': body[:5000],
            'snippet': msg_data.get('snippet', ''),
            'attachments': attachments
        })
    
    return emails

def parse_deadline_from_text(text: str) -> Optional[str]:
    """Parse a deadline from unstructured text (e.g., 'Sept 15', '15th September')."""
    patterns = [
        r'(\d{4}[-/]\d{1,2}[-/]\d{1,2})',  # 2026-09-15
        r'(\d{1,2}[-/]\d{1,2}[-/]\d{4})',  # 15/09/2026
        r'(September|Sept|Oct|November|Dec|January|Jan|February|Feb|March|Mar|April|Apr|May|June|Jun|July|Jul|August|Aug)\s+\d{1,2},?\s+\d{4}',  # Sept 15, 2026
        r'(\d{1,2}\s+(September|Sept|Oct|November|Dec|January|Jan|February|Feb|March|Mar|April|Apr|May|June|Jun|July|Jul|August|Aug)\s+\d{4})',  # 15 Sept 2026
        r'(deadline|last date|register by)\s*[:.]?\s*(September|Sept|Oct|November|Dec|January|Jan|February|Feb|March|Mar|April|Apr|May|June|Jun|July|Jul|August|Aug)\s+\d{1,2},?\s+\d{4}',  # deadline: Sept 15, 2026
    ]
    
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                parsed = dateparser.parse(match.group(1))
                if parsed:
                    return parsed.strftime("%Y-%m-%d")
            except:
                pass
    
    return None

def calculate_priority(event_data: Dict) -> int:
    """Score hackathon from 1-10 based on urgency and value."""
    score = 5  # Base
    
    # Urgency (closer deadline = higher priority)
    if event_data.get('deadline'):
        try:
            deadline_date = datetime.datetime.strptime(event_data['deadline'], "%Y-%m-%d")
            days_until = (deadline_date - datetime.datetime.now()).days
            if days_until <= 3:
                score += 4
            elif days_until <= 7:
                score += 2
            elif days_until <= 14:
                score += 1
        except:
            pass
    
    # Prize (higher prize = higher priority)
    if event_data.get('prize'):
        prize = event_data['prize'].lower()
        if any(word in prize for word in ['₹', '$', '€', 'lakh', 'crore', 'million', 'billion']):
            score += 2
    
    # Has URL (more legitimate)
    if event_data.get('url'):
        score += 1
    
    return min(score, 10)  # Cap at 10

def is_similar_duplicate(name1: str, name2: str, threshold: float = 0.8) -> bool:
    """Check if two hackathon names are similar (handles typos and variations)."""
    clean1 = re.sub(r'[^a-zA-Z0-9\s]', '', name1.lower())
    clean2 = re.sub(r'[^a-zA-Z0-9\s]', '', name2.lower())
    return SequenceMatcher(None, clean1, clean2).ratio() >= threshold

def classify_email(subject: str, snippet: str) -> Dict:
    prompt = f"""
    Classify this email. Subject: {subject}. Snippet: {snippet}.
    
    Return ONLY a JSON object with:
    - "category": one of ["Hackathon", "Meeting", "Deadline", "Junk", "Other"]
    - "confidence": integer 0-100
    - "reason": brief explanation
    """
    
    response = genai_client.models.generate_content(
        model="gemini-3.6-flash",
        contents={"parts": [{"text": prompt}]}
    )
    
    try:
        text = response.text
        json_match = re.search(r'\{.*\}', text, re.DOTALL)
        if json_match:
            return json.loads(json_match.group())
    except:
        pass
    
    return {"category": "Other", "confidence": 50, "reason": "Failed to parse"}

def extract_event_details(subject: str, body: str, attachments: List[Dict] = None) -> Dict:
    prompt = f"""
    Extract hackathon event details from this email.
    Subject: {subject}
    Body: {body[:3000]}
    
    Return ONLY a JSON object with these fields:
    {{
        "name": "Full event name",
        "deadline": "Registration deadline in YYYY-MM-DD format",
        "event_date": "Event date in YYYY-MM-DD format (if mentioned)",
        "prize": "Prize pool or rewards",
        "url": "Registration or website URL",
        "summary": "One-sentence summary",
        "confidence": 0-100
    }}
    If a field is missing, use null.
    """
    
    # Initialize parts
    parts = [{"text": prompt}]
    
    # Handle attachments (PDF + Images)
    if attachments:
        for att in attachments[:1]:
            filename = att['filename'].lower()
            if filename.endswith('.pdf'):
                mime_type = "application/pdf"
            elif filename.endswith(('.jpg', '.jpeg')):
                mime_type = "image/jpeg"
            elif filename.endswith('.png'):
                mime_type = "image/png"
            elif filename.endswith('.gif'):
                mime_type = "image/gif"
            else:
                continue  # Skip unknown types
            
            parts.append({
                "inline_data": {
                    "mime_type": mime_type,
                    "data": base64.b64encode(att['data']).decode('utf-8')
                }
            })
    
    try:
        response = genai_client.models.generate_content(
            model="gemini-3.6-flash",
            contents=[{"parts": parts}]
        )
        
        text = response.text
        json_match = re.search(r'\{.*\}', text, re.DOTALL)
        if json_match:
            result = json.loads(json_match.group())
            
            # If deadline is missing, try parsing from text
            if result.get('deadline') is None:
                parsed = parse_deadline_from_text(f"{subject} {body}")
                if parsed:
                    result['deadline'] = parsed
                    result['confidence'] = min(result.get('confidence', 0) + 10, 100)
            
            return result
    except Exception as e:
        print(f"Extraction error: {e}")
    
    # Fallback with basic info and deadline parsing
    fallback = {
        "name": subject,
        "deadline": parse_deadline_from_text(f"{subject} {body}"),
        "event_date": None,
        "prize": None,
        "url": None,
        "summary": None,
        "confidence": 0
    }
    return fallback

# ---------- FIRESTORE OPERATIONS ----------
EVENTS_COLLECTION = "hackathon_events"

def send_discord_alert(message: str):
    if not DISCORD_WEBHOOK_URL:
        print(f"📢 Alert (would send to Discord): {message}")
        return
    
    try:
        payload = {"content": message}
        requests.post(DISCORD_WEBHOOK_URL, json=payload, timeout=5)
    except Exception as e:
        print(f"Discord error: {e}")

def get_calendar_service():
    creds = None
    if os.path.exists('token.pickle'):
        with open('token.pickle', 'rb') as token:
            creds = pickle.load(token)
    
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', GMAIL_SCOPES)
            creds = flow.run_local_server(port=0)
        with open('token.pickle', 'wb') as token:
            pickle.dump(creds, token)
    
    return build('calendar', 'v3', credentials=creds)

def create_calendar_reminder(event_data: Dict):
    deadline = event_data.get('deadline')
    if not deadline:
        return
    
    try:
        deadline_date = datetime.datetime.strptime(deadline, "%Y-%m-%d")
        reminder_date = deadline_date - datetime.timedelta(days=2)
        
        service = get_calendar_service()
        event = {
            'summary': f"⚠️ DEADLINE: {event_data.get('name', 'Hackathon')}",
            'description': f"Registration deadline for {event_data.get('name')}\nPrize: {event_data.get('prize', 'N/A')}\nURL: {event_data.get('url', '')}",
            'start': {'date': reminder_date.strftime("%Y-%m-%d")},
            'end': {'date': reminder_date.strftime("%Y-%m-%d")},
            'reminders': {'useDefault': True}
        }
        service.events().insert(calendarId=GOOGLE_CALENDAR_ID, body=event).execute()
        print(f"✅ Calendar reminder added for {event_data.get('name')}")
    except Exception as e:
        print(f"Calendar error: {e}")

def check_and_save_event(event_data: Dict, logger: AgentLogger) -> Dict:
    event_name = event_data.get('name', 'Unknown Event')
    new_deadline = event_data.get('deadline')
    
    doc_ref = db.collection(EVENTS_COLLECTION).document(event_name)
    doc = doc_ref.get()
    
    result = {"action": "unknown", "event": event_name}
    
    if doc.exists:
        old_data = doc.to_dict()
        old_deadline = old_data.get('deadline')
        
        # Check if this is a duplicate with slight name variation
        existing_name = old_data.get('name', '')
        
        if existing_name and is_similar_duplicate(event_name, existing_name):
            # Check if deadline changed
            if old_deadline and new_deadline and old_deadline != new_deadline:
                doc_ref.update({
                    "deadline": new_deadline,
                    "updated_at": datetime.datetime.now().isoformat(),
                    "previous_deadline": old_deadline
                })
                result["action"] = "deadline_updated"
                result["old_deadline"] = old_deadline
                result["new_deadline"] = new_deadline
                logger.log_step("deadline_change", {"old": old_deadline, "new": new_deadline})
                send_discord_alert(f"🔔 **DEADLINE CHANGED**: {event_name}\nOld: {old_deadline}\nNew: {new_deadline}")
                return result
            else:
                result["action"] = "duplicate"
                logger.log_step("duplicate_skipped", {"name": event_name})
                return result
        else:
            # Not a duplicate, but same doc name - update
            if old_deadline and new_deadline and old_deadline != new_deadline:
                doc_ref.update({
                    "deadline": new_deadline,
                    "updated_at": datetime.datetime.now().isoformat()
                })
                result["action"] = "deadline_updated"
                result["old_deadline"] = old_deadline
                result["new_deadline"] = new_deadline
                logger.log_step("deadline_change", {"old": old_deadline, "new": new_deadline})
                send_discord_alert(f"🔔 **DEADLINE CHANGED**: {event_name}\nOld: {old_deadline}\nNew: {new_deadline}")
                return result
            else:
                result["action"] = "duplicate"
                logger.log_step("duplicate_skipped", {"name": event_name})
                return result
    else:
        event_data['discovered_at'] = datetime.datetime.now().isoformat()
        doc_ref.set(event_data)
        result["action"] = "created"
        logger.log_step("event_saved", {"name": event_name})
        
        priority = calculate_priority(event_data)
        emoji = "🔥" if priority >= 8 else "💡" if priority >= 6 else "📌"
        send_discord_alert(
            f"{emoji} **New Hackathon Found** (Priority: {priority}/10)\n"
            f"📌 {event_name}\n"
            f"📅 Deadline: {new_deadline}\n"
            f"🏆 Prize: {event_data.get('prize', 'N/A')}\n"
            f"🔗 {event_data.get('url', 'No URL')}"
        )
        
        if new_deadline:
            create_calendar_reminder(event_data)
        
        return result

def run_hackathon_radar_pipeline(max_emails: int = 3) -> Dict:
    logger = AgentLogger()
    logger.log_step("pipeline_started", {"max_emails": max_emails})
    
    emails = fetch_unread_emails(max_results=max_emails)
    logger.log_step("emails_fetched", {"count": len(emails)})
    
    if not emails:
        logger.log_final({"status": "no_emails"})
        return {"status": "no_emails", "run_id": logger.run_id}
    
    processed = []
    hackathons_found = 0
    duplicates = 0
    updates = 0
    
    for email in emails:
        classification = classify_email(email['subject'], email['snippet'])
        logger.log_step("classification", 
                        {"subject": email['subject'], "category": classification.get('category')},
                        confidence=classification.get('confidence'))
        
        if classification.get('category') != 'Hackathon':
            continue
        
        event_data = extract_event_details(
            email['subject'], 
            email['body'], 
            email.get('attachments')
        )
        logger.log_step("extraction", {"subject": email['subject']}, 
                       confidence=event_data.get('confidence'))
        
        if not event_data.get('name'):
            continue
        
        save_result = check_and_save_event(event_data, logger)
        
        if save_result['action'] == 'created':
            hackathons_found += 1
        elif save_result['action'] == 'deadline_updated':
            updates += 1
        elif save_result['action'] == 'duplicate':
            duplicates += 1
        
        processed.append(save_result)
    
    result = {
        "status": "completed",
        "run_id": logger.run_id,
        "total_emails": len(emails),
        "hackathons_found": hackathons_found,
        "duplicates": duplicates,
        "deadline_updates": updates,
        "processed": processed
    }
    
    logger.log_final(result)
    return result

app = FastAPI(title="Hackathon Radar Agent", description="Autonomous Taskmaster Agent")

@app.get("/")
def root():
    return {
        "status": "Hackathon Radar Agent is running",
        "framework": "GenAI SDK (Google Agent Framework)",
        "services": ["Gmail API", "Firestore", "Google Calendar", "Cloud Run"],
        "version": "1.0"
    }

@app.get("/health")
def health_check():
    """Health check endpoint for production monitoring."""
    try:
        events_count = len(list(db.collection(EVENTS_COLLECTION).stream()))
        firestore_status = "connected"
    except Exception as e:
        firestore_status = f"error: {str(e)}"
        events_count = 0
    
    return {
        "status": "healthy",
        "services": {
            "firestore": firestore_status,
            "gemini": "connected" if GEMINI_API_KEY else "missing key",
            "gmail": "configured" if os.path.exists('credentials.json') else "missing credentials"
        },
        "total_events": events_count,
        "last_run": datetime.datetime.now().isoformat(),
        "framework": "GenAI SDK (Google Agent Framework)",
        "version": "1.0"
    }

@app.post("/run")
def run_agent():
    try:
        result = run_hackathon_radar_pipeline(max_emails=3)
        return {"status": "completed", "result": result}
    except Exception as e:
        return {"status": "error", "error": str(e)}

# ---------- LOCAL TESTING ----------
if __name__ == "__main__":
    print("🚀 Running Hackathon Radar Agent locally...")
    print("Using GenAI SDK as Google Agent Framework\n")
    result = run_hackathon_radar_pipeline(max_emails=5)
    print(json.dumps(result, indent=2))