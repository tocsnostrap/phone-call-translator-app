#!/usr/bin/env python3
"""
WhatsApp Translator App - Arabic ↔ English Translation Service
Real-time translation bot for WhatsApp Business API
"""

import os
import json
import logging
import asyncio
from typing import Optional, Dict, Tuple
from datetime import datetime, timedelta
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
import uvicorn
import httpx
from pydantic import BaseModel, Field
import redis
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Logging setup
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = FastAPI(title="WhatsApp Translator", version="1.0.0")

# Configuration
WHATSAPP_API_TOKEN = os.getenv("WHATSAPP_API_TOKEN", "")
WHATSAPP_BUSINESS_ACCOUNT_ID = os.getenv("WHATSAPP_BUSINESS_ACCOUNT_ID", "")
WEBHOOK_VERIFY_TOKEN = os.getenv("WEBHOOK_VERIFY_TOKEN", "whatsapp-translator-token")
GOOGLE_CLOUD_API_KEY = os.getenv("GOOGLE_CLOUD_API_KEY", "")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
TRANSLATION_PRICE_PER_CHAR = float(os.getenv("TRANSLATION_PRICE_PER_CHAR", "0.0001"))  # $0.0001 per character

# Models
class TranslationRequest(BaseModel):
    text: str
    target_language: Optional[str] = "en"
    source_language: Optional[str] = None

class TranslationResponse(BaseModel):
    translated_text: str
    source_language: str
    target_language: str
    confidence: Optional[float] = None

class UserBalance(BaseModel):
    phone_number: str
    balance: float
    currency: str = "SAR"
    last_updated: datetime

# Initialize Redis for caching and user management
try:
    redis_client = redis.from_url(REDIS_URL)
    redis_client.ping()
    logger.info("Redis connected successfully")
except Exception as e:
    logger.error(f"Redis connection failed: {e}")
    redis_client = None

class WhatsAppBot:
    """WhatsApp Business API wrapper with translation capabilities."""
    
    def __init__(self, token: str, business_account_id: str):
        self.token = token
        self.business_account_id = business_account_id
        self.api_url = f"https://graph.facebook.com/v18.0/{business_account_id}/messages"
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
                    logger.error(f"Failed to send message: {response.status_code} - {response.text}")
                    return False
        except Exception as e:
            logger.error(f"Error sending message: {e}")
            return False
    
    async def send_translation_message(self, phone_number: str, original: str, translated: str, 
                                      source_lang: str, target_lang: str) -> bool:
        """Send a formatted translation message."""
        message = f"""
🌐 Translation Complete:

📝 Original ({source_lang.upper()}):
{original}

✅ Translated ({target_lang.upper()}):
{translated}

💬 Characters: {len(original)}
💰 Cost: {len(original) * TRANSLATION_PRICE_PER_CHAR:.4f} SAR
        """.strip()
        
        return await self.send_message(phone_number, message)

class TranslationService:
    """Google Translate API service with caching."""
    
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.base_url = "https://translation.googleapis.com/language/translate/v2"
    
    async def detect_language(self, text: str) -> Tuple[str, float]:
        """Detect language of text using Google Translate API."""
        if not self.api_key:
            logger.warning("Google Cloud API key not configured")
            return "unknown", 0.0
        
        # Simple heuristic for Arabic/English detection
        arabic_chars = sum(1 for char in text if '\u0600' <= char <= '\u06FF')
        english_chars = sum(1 for char in text if 'a' <= char.lower() <= 'z')
        
        if arabic_chars > english_chars:
            return "ar", 0.9
        elif english_chars > arabic_chars:
            return "en", 0.9
        else:
            # Fallback to Google API
            params = {
                "q": text,
                "key": self.api_key
            }
            
            try:
                async with httpx.AsyncClient() as client:
                    response = await client.post(
                        f"{self.base_url}/detect",
                        params=params,
                        timeout=5
                    )
                    if response.status_code == 200:
                        data = response.json()
                        if "data" in data and "detections" in data["data"]:
                            detection = data["data"]["detections"][0][0]
                            return detection["language"], detection["confidence"]
            except Exception as e:
                logger.error(f"Language detection failed: {e}")
        
        return "unknown", 0.5
    
    async def translate(self, text: str, target_language: str = "en", 
                       source_language: str = None) -> TranslationResponse:
        """Translate text using Google Translate API with caching."""
        # Generate cache key
        cache_key = f"translation:{hash(text)}:{target_language}:{source_language or 'auto'}"
        
        # Check cache
        if redis_client:
            cached = redis_client.get(cache_key)
            if cached:
                logger.info(f"Cache hit for {cache_key}")
                return TranslationResponse(**json.loads(cached))
        
        # Detect language if not provided
        if not source_language:
            source_language, confidence = await self.detect_language(text)
        else:
            confidence = 0.9
        
        # Translate using Google API
        params = {
            "q": text,
            "target": target_language,
            "key": self.api_key,
            "format": "text"
        }
        
        if source_language and source_language != "unknown":
            params["source"] = source_language
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.base_url,
                    params=params,
                    timeout=10
                )
                
                if response.status_code == 200:
                    data = response.json()
                    translated_text = data["data"]["translations"][0]["translatedText"]
                    
                    result = TranslationResponse(
                        translated_text=translated_text,
                        source_language=source_language,
                        target_language=target_language,
                        confidence=confidence
                    )
                    
                    # Cache result (1 hour TTL)
                    if redis_client:
                        redis_client.setex(cache_key, 3600, json.dumps(result.dict()))
                    
                    return result
                else:
                    logger.error(f"Translation API error: {response.status_code} - {response.text}")
                    raise HTTPException(status_code=500, detail="Translation service error")
        
        except Exception as e:
            logger.error(f"Translation failed: {e}")
            raise HTTPException(status_code=500, detail=f"Translation failed: {str(e)}")

class UserManager:
    """Manage user balances and billing."""
    
    def __init__(self):
        self.balance_prefix = "user:balance:"
        self.transaction_prefix = "user:transactions:"
    
    def get_user_balance(self, phone_number: str) -> float:
        """Get user's current balance."""
        if not redis_client:
            return 100.0  # Default balance for testing
        
        balance = redis_client.get(f"{self.balance_prefix}{phone_number}")
        return float(balance) if balance else 100.0  # Default 100 SAR
    
    def update_user_balance(self, phone_number: str, amount: float) -> bool:
        """Update user balance (positive for credit, negative for charge)."""
        if not redis_client:
            return True
        
        try:
            current = self.get_user_balance(phone_number)
            new_balance = current + amount
            
            # Ensure balance doesn't go negative
            if new_balance < 0:
                return False
            
            redis_client.set(f"{self.balance_prefix}{phone_number}", str(new_balance))
            
            # Log transaction
            transaction = {
                "phone_number": phone_number,
                "amount": amount,
                "timestamp": datetime.now().isoformat(),
                "new_balance": new_balance
            }
            redis_client.rpush(
                f"{self.transaction_prefix}{phone_number}",
                json.dumps(transaction)
            )
            
            return True
        except Exception as e:
            logger.error(f"Failed to update balance: {e}")
            return False
    
    def charge_for_translation(self, phone_number: str, text_length: int) -> bool:
        """Charge user for translation based on character count."""
        cost = text_length * TRANSLATION_PRICE_PER_CHAR
        return self.update_user_balance(phone_number, -cost)

# Initialize services
bot = WhatsAppBot(WHATSAPP_API_TOKEN, WHATSAPP_BUSINESS_ACCOUNT_ID)
translator = TranslationService(GOOGLE_CLOUD_API_KEY)
user_manager = UserManager()

# Conversation states
active_conversations = {}

async def handle_whatsapp_message(phone_number: str, message_text: str) -> str:
    """Handle incoming WhatsApp messages for translation."""
    # Clean and validate message
    message_text = message_text.strip()
    if not message_text or len(message_text) < 1:
        return "Please send text to translate."
    
    # Check user balance
    balance = user_manager.get_user_balance(phone_number)
    if balance <= 0:
        return f"❌ Insufficient balance. Please top up. Current balance: {balance:.2f} SAR"
    
    # Detect if user wants translation or other command
    if message_text.lower().startswith(("/help", "help", "مساعدة")):
        return get_help_message(phone_number, balance)
    
    elif message_text.lower().startswith(("/balance", "balance", "رصيد")):
        return f"💰 Your balance: {balance:.2f} SAR\n💵 Price: {TRANSLATION_PRICE_PER_CHAR:.4f} SAR per character"
    
    elif message_text.lower().startswith(("/lang", "language", "لغة")):
        return "🌐 Available languages:\n- Arabic (ar)\n- English (en)\n\nUsage: /lang ar en (translate from Arabic to English)"
    
    elif message_text.lower().startswith(("/topup", "topup", "شحن")):
        return "💳 To top up your balance:\n1. Visit our website: https://translator.example.com/topup\n2. Use promo code WELCOME10 for 10% bonus\n3. Contact support for bank transfer"
    
    else:
        # Perform translation
        try:
            # Auto-detect target language (opposite of source)
            source_lang, confidence = await translator.detect_language(message_text)
            
            if source_lang == "ar":
                target_lang = "en"
            elif source_lang == "en":
                target_lang = "ar"
            else:
                # Default to English if unknown
                target_lang = "en"
                source_lang = "auto"
            
            # Translate
            translation = await translator.translate(
                message_text,
                target_language=target_lang,
                source_language=source_lang if source_lang != "unknown" else None
            )
            
            # Charge user
            charged = user_manager.charge_for_translation(phone_number, len(message_text))
            if not charged:
                return "❌ Payment processing failed. Please check your balance."
            
            # Send translation via WhatsApp
            await bot.send_translation_message(
                phone_number,
                message_text,
                translation.translated_text,
                translation.source_language,
                translation.target_language
            )
            
            # Return confirmation
            new_balance = user_manager.get_user_balance(phone_number)
            return f"✅ Translation sent! New balance: {new_balance:.2f} SAR"
        
        except Exception as e:
            logger.error(f"Translation error: {e}")
            return f"❌ Translation failed: {str(e)}"

def get_help_message(phone_number: str, balance: float) -> str:
    """Generate help message."""
    return f"""
🤖 WhatsApp Translator Bot - Help

📱 Commands:
• Send any text → Auto-translate (Arabic ↔ English)
• /help → Show this message
• /balance → Check your balance
• /lang → Set languages
• /topup → Add credit to your account

💰 Pricing:
• {TRANSLATION_PRICE_PER_CHAR:.4f} SAR per character
• Your balance: {balance:.2f} SAR

🌍 Languages:
• Arabic (ar) ↔ English (en)
• Auto-detection enabled

💼 For businesses:
• Bulk translation discounts
• API access available
• Custom integration

📞 Support: support@translator.example.com
🌐 Website: https://translator.example.com

Start by sending any text in Arabic or English!
    """.strip()

# API Endpoints
@app.get("/webhook")
async def verify_webhook(request: Request):
    """Webhook verification for WhatsApp."""
    verify_token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")
    
    if verify_token == WEBHOOK_VERIFY_TOKEN:
        logger.info("Webhook verified successfully")
        return int(challenge)
    else:
        logger.error(f"Webhook verification failed. Expected: {WEBHOOK_VERIFY_TOKEN}, Got: {verify_token}")
        raise HTTPException(status_code=403, detail="Verification failed")

@app.post("/webhook")
async def handle_webhook(request: Request):
    """Handle incoming WhatsApp messages."""
    payload = await request.json()
    logger.info(f"Webhook received: {json.dumps(payload, indent=2)[:500]}...")
    
    try:
        entry = payload["entry"][0]
        changes = entry["changes"][0]
        value = changes["value"]
        
        # Check if this is a message
        if "messages" in value:
            message_obj = value["messages"][0]
            phone_number = message_obj["from"]
            
            # Extract message text
            if "text" in message_obj:
                message_text = message_obj["text"]["body"]
                logger.info(f"Message from {phone_number}: {message_text}")
                
                # Process message
                response = await handle_whatsapp_message(phone_number, message_text)
                
                # Send response
                await bot.send_message(phone_number, response)
                
                logger.info(f"Response sent to {phone_number}")
        
        # Handle status updates
        elif "statuses" in value:
            status = value["statuses"][0]
            logger.info(f"Message status: {status['status']} for {status['recipient_id']}")
    
    except KeyError as e:
        logger.error(f"Invalid webhook payload structure: {e}")
    except Exception as e:
        logger.error(f"Error handling webhook: {e}")
    
    return JSONResponse({"status": "ok"})

@app.post("/api/translate")
async def api_translate(request: TranslationRequest):
    """Public API endpoint for translation."""
    try:
        result = await translator.translate(
            request.text,
            request.target_language,
            request.source_language
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/balance/{phone_number}")
async def get_balance(phone_number: str):
    """Get user balance."""
    balance = user_manager.get_user_balance(phone_number)
    return {
        "phone_number": phone_number,
        "balance": balance,
        "currency": "SAR",
        "price_per_char": TRANSLATION_PRICE_PER_CHAR
    }

@app.post("/api/topup")
async def top_up_balance(phone_number: str, amount: float):
    """Top up user balance."""
    success = user_manager.update_user_balance(phone_number, amount)
    if success:
        new_balance = user_manager.get_user_balance(phone_number)
        return {
            "success": True,
            "phone_number": phone_number,
            "amount_added": amount,
            "new_balance": new_balance
        }
    else
@app.get("/")
async def health():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "WhatsApp Translator",
        "version": "1.0.0",
        "timestamp": datetime.now().isoformat()
    }

@app.get("/stats")
async def get_stats():
    """Get service statistics."""
    if redis_client:
        # Count active users (users with balance > 0)
        keys = redis_client.keys("user:balance:*")
        active_users = 0
        total_balance = 0.0
        
        for key in keys:
            balance = float(redis_client.get(key))
            if balance > 0:
                active_users += 1
                total_balance += balance
        
        return {
            "active_users": active_users,
            "total_balance_sar": total_balance,
            "translation_price_per_char": TRANSLATION_PRICE_PER_CHAR,
            "uptime": "N/A"  # In production, calculate from start time
        }
    else:
        return {
            "active_users": 0,
            "total_balance_sar": 0.0,
            "translation_price_per_char": TRANSLATION_PRICE_PER_CHAR,
            "redis": "not_connected"
        }

def main():
    """Main entry point."""
    print("""
╔══════════════════════════════════════════════════════════╗
║               WhatsApp Translator App                    ║
║          Arabic ↔ English Translation Service            ║
║                  Version 1.0.0                           ║
╚══════════════════════════════════════════════════════════╝

Configuration:
  WhatsApp Business Account: {}
  Google Cloud API Key: {}
  Redis: {}
  Translation Price: {} SAR per character

Endpoints:
  • Health: http://localhost:8000/
  • Webhook: http://localhost:8000/webhook
  • API Translate: http://localhost:8000/api/translate
  • User Balance: http://localhost:8000/api/balance/<phone>
  • Stats: http://localhost:8000/stats

To use:
  1. Configure WhatsApp webhook with verify token: {}
  2. Send messages to your WhatsApp number
  3. Users get auto-translated messages

Pricing Model:
  • {} SAR per character
  • Default user balance: 100 SAR
  • Auto-detection: Arabic ↔ English

Support: support@translator.example.com
    """.format(
        WHATSAPP_BUSINESS_ACCOUNT_ID[:10] + "..." if WHATSAPP_BUSINESS_ACCOUNT_ID else "Not set",
        "Set" if GOOGLE_CLOUD_API_KEY else "Not set",
        "Connected" if redis_client else "Not connected",
        TRANSLATION_PRICE_PER_CHAR,
        WEBHOOK_VERIFY_TOKEN,
        TRANSLATION_PRICE_PER_CHAR
    ))
    
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")

if __name__ == "__main__":
    main()
