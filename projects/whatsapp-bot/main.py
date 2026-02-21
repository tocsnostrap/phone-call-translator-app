#!/usr/bin/env python3
"""
WhatsApp Business Bot — Ready-to-deploy chatbot for WhatsApp Cloud API.
Handles lead qualification, appointment booking, and customer support.
"""

import os
import json
import logging
from typing import Optional
from datetime import datetime
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
import uvicorn
import httpx

# Logging setup
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI()

# Configuration
WHATSAPP_API_TOKEN = os.getenv("WHATSAPP_API_TOKEN", "")
WHATSAPP_BUSINESS_ACCOUNT_ID = os.getenv("WHATSAPP_BUSINESS_ACCOUNT_ID", "")
WEBHOOK_VERIFY_TOKEN = os.getenv("WEBHOOK_VERIFY_TOKEN", "fred-whatsapp-bot")

# Bot responses (customizable)
RESPONSES = {
    "greeting": "👋 Hi! I'm an AI assistant. How can I help you today?",
    "lead_qualify": "What's your primary interest?\n1️⃣ Booking a consultation\n2️⃣ Product inquiry\n3️⃣ Support",
    "appointment": "Great! When would you like to schedule? (e.g., Tomorrow 2PM, Monday 10AM)",
    "confirm": "✅ Got it! We'll confirm your appointment shortly.",
    "error": "Sorry, I didn't understand. Can you rephrase?",
}


class WhatsAppBot:
    """WhatsApp Business API wrapper."""

    def __init__(self, token: str, business_account_id: str):
        self.token = token
        self.business_account_id = business_account_id
        self.api_url = f"https://graph.instagram.com/v18.0/{business_account_id}/messages"
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

    async def send_message(self, phone_number: str, message: str) -> bool:
        """Send a text message via WhatsApp."""
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": phone_number,
            "type": "text",
            "text": {"preview_url": False, "body": message},
        }

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.api_url, json=payload, headers=self.headers, timeout=10
                )
                if response.status_code == 200:
                    logger.info(f"Message sent to {phone_number}")
                    return True
                else:
                    logger.error(f"Failed: {response.text}")
                    return False
        except Exception as e:
            logger.error(f"Error sending message: {e}")
            return False

    async def send_template(
        self,
        phone_number: str,
        template_name: str,
        parameters: Optional[list] = None,
    ) -> bool:
        """Send a template message (for common flows)."""
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": phone_number,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": "en_US"},
            },
        }

        if parameters:
            payload["template"]["parameters"] = {"body": {"parameters": parameters}}

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.api_url, json=payload, headers=self.headers, timeout=10
                )
                if response.status_code == 200:
                    logger.info(f"Template sent to {phone_number}")
                    return True
                else:
                    logger.error(f"Template failed: {response.text}")
                    return False
        except Exception as e:
            logger.error(f"Error sending template: {e}")
            return False


# Initialize bot
bot = WhatsAppBot(WHATSAPP_API_TOKEN, WHATSAPP_BUSINESS_ACCOUNT_ID)

# Simple conversation state (in production, use a database)
conversations = {}


class ConversationState:
    """Track conversation state for each user."""

    def __init__(self, phone: str):
        self.phone = phone
        self.created_at = datetime.now()
        self.stage = "greeting"  # greeting → qualify → collect_info → confirm
        self.info = {}

    def is_fresh(self) -> bool:
        """Check if conversation is still active (within 1 hour)."""
        age = (datetime.now() - self.created_at).total_seconds()
        return age < 3600


def get_or_create_conversation(phone: str) -> ConversationState:
    """Get or create conversation state for a user."""
    if phone not in conversations or not conversations[phone].is_fresh():
        conversations[phone] = ConversationState(phone)
    return conversations[phone]


async def handle_message(phone: str, message: str) -> str:
    """Process user message and return bot response."""
    conv = get_or_create_conversation(phone)

    message = message.strip().lower()

    # Stage 1: Greeting
    if conv.stage == "greeting":
        conv.stage = "qualify"
        return RESPONSES["lead_qualify"]

    # Stage 2: Qualification
    elif conv.stage == "qualify":
        if message in ["1", "consultation", "1️⃣"]:
            conv.info["interest"] = "consultation"
            conv.stage = "collect_info"
            return RESPONSES["appointment"]
        elif message in ["2", "product", "2️⃣"]:
            conv.info["interest"] = "product"
            return "Tell me more about what you're looking for!"
        elif message in ["3", "support", "3️⃣"]:
            conv.info["interest"] = "support"
            return "How can we help you? Describe the issue."
        else:
            return RESPONSES["error"]

    # Stage 3: Collect info
    elif conv.stage == "collect_info":
        conv.info["appointment_time"] = message
        conv.stage = "confirm"
        return RESPONSES["confirm"]

    # Stage 4: Confirmation
    elif conv.stage == "confirm":
        return "Thanks for getting in touch. Someone will contact you shortly!"

    return RESPONSES["error"]


@app.get("/webhook")
async def verify_webhook(request: Request):
    """Webhook verification for WhatsApp."""
    verify_token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")

    if verify_token == WEBHOOK_VERIFY_TOKEN:
        logger.info("Webhook verified")
        return int(challenge)
    else:
        logger.error("Webhook verification failed")
        raise HTTPException(status_code=403, detail="Verification failed")


@app.post("/webhook")
async def handle_webhook(request: Request):
    """Handle incoming WhatsApp messages."""
    payload = await request.json()

    logger.info(f"Webhook received: {json.dumps(payload, indent=2)}")

    # Parse the payload
    try:
        entry = payload["entry"][0]
        changes = entry["changes"][0]
        value = changes["value"]

        # Check if this is a message
        if "messages" in value:
            message_obj = value["messages"][0]
            phone_number = message_obj["from"]
            message_text = message_obj["text"]["body"]

            logger.info(f"Message from {phone_number}: {message_text}")

            # Generate response
            response = await handle_message(phone_number, message_text)

            # Send response
            await bot.send_message(phone_number, response)

            # Log interaction (in production, save to database)
            logger.info(f"Response sent: {response}")

    except Exception as e:
        logger.error(f"Error handling webhook: {e}")

    # Always return 200 to WhatsApp
    return JSONResponse({"status": "ok"})


@app.get("/")
async def health():
    """Health check."""
    return {"status": "ok", "bot": "WhatsApp Bot Running"}


@app.get("/send-test")
async def send_test(phone: str = ""):
    """Test endpoint to send a message (for demo)."""
    if not phone:
        return {"error": "Phone number required (with country code, e.g., 966512345678)"}

    success = await bot.send_message(
        phone, "🧪 Test message from WhatsApp Bot. It's working!"
    )
    return {"sent": success, "phone": phone}


@app.get("/stats")
async def get_stats():
    """Get bot statistics."""
    return {
        "total_conversations": len(conversations),
        "active_conversations": sum(1 for c in conversations.values() if c.is_fresh()),
    }


def main():
    print("""
╔════════════════════════════════════════════╗
║        WhatsApp Business Bot              ║
║    Starting on http://localhost:8000       ║
╚════════════════════════════════════════════╝

Configuration:
  WEBHOOK_VERIFY_TOKEN: {}
  Business Account ID: {}

To use:
  1. Deploy this bot to a public URL (ngrok, VPS)
  2. Configure WhatsApp webhook:
     - URL: https://yourdomain.com/webhook
     - Verify token: {}
     - Subscribe to 'messages' event
  3. Send test: curl 'http://localhost:8000/send-test?phone=966512345678'
""".format(WEBHOOK_VERIFY_TOKEN, WHATSAPP_BUSINESS_ACCOUNT_ID, WEBHOOK_VERIFY_TOKEN))

    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")


if __name__ == "__main__":
    main()
