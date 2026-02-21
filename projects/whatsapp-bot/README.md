# WhatsApp Business Bot

Production-ready chatbot for WhatsApp Cloud API. Handles lead qualification, appointment booking, and customer support.

## Features

- **Lead Qualification** — Auto-qualify inbound inquiries
- **Appointment Booking** — Collect availability and confirm
- **Conversation State** — Tracks multi-turn conversations
- **Customizable Responses** — Easy to modify bot personality
- **Webhook Integration** — Real WhatsApp Cloud API integration
- **Production Ready** — Error handling, logging, health checks

## Setup (5 minutes)

### 1. Create WhatsApp Business Account

- Go to [Meta Business Suite](https://business.facebook.com)
- Create a WhatsApp Business Account
- Generate API token (System User → Permissions → whatsapp_business_messaging)
- Get your Business Account ID

### 2. Configure Environment

```bash
cp .env.example .env
```

Edit `.env`:
```
WHATSAPP_API_TOKEN=your_api_token_here
WHATSAPP_BUSINESS_ACCOUNT_ID=your_business_account_id
WEBHOOK_VERIFY_TOKEN=your_secure_token_here
```

### 3. Install & Run

```bash
pip install -r requirements.txt
python main.py
```

Bot runs on `http://localhost:8000`

### 4. Expose to Internet (for webhook)

Use ngrok or deploy to VPS:

```bash
ngrok http 8000
# Or deploy to VPS at https://yourdomain.com
```

### 5. Configure WhatsApp Webhook

In [Meta App Dashboard](https://developers.facebook.com):

1. Go to Settings → Configuration
2. Add webhook:
   - **Callback URL:** `https://yourdomain.com/webhook`
   - **Verify Token:** Your token from `.env`
   - **Subscribe to:** `messages`

3. Send test from WhatsApp
4. Bot should respond automatically!

## How It Works

```
User sends message → Webhook → Bot processes → Response sent back
                                ↓
                        Conversation state tracked
                        (greeting → qualify → collect → confirm)
```

## Customization

Edit `RESPONSES` dict in `main.py`:

```python
RESPONSES = {
    "greeting": "Hi! How can I help?",
    "lead_qualify": "What's your interest?",
    # ... etc
}
```

Or modify the state machine in `handle_message()` for different flows.

## Testing

```bash
# Health check
curl http://localhost:8000

# Send test message
curl 'http://localhost:8000/send-test?phone=966512345678'

# Get stats
curl http://localhost:8000/stats
```

## Production Deployment

1. Deploy to VPS (AWS, DigitalOcean, etc.)
2. Use HTTPS (Let's Encrypt)
3. Configure firewall (only allow Meta IPs)
4. Add database for conversation logging
5. Monitor logs and errors

## Cost

- Free with WhatsApp Business API
- Pay per message sent (starts at ~$0.01/msg depending on region)

## Next Steps

- Add more sophisticated AI responses (OpenAI, Claude)
- Integrate with CRM (Salesforce, HubSpot)
- Add database for persistent storage
- Implement templates for scheduled messages
- Build admin dashboard

---

**Perfect for:** Service providers, agencies, local businesses, consultants
