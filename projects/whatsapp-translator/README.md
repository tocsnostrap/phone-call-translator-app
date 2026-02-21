# WhatsApp Translator App 🌐

**Real-time Arabic ↔ English Translation Service for Saudi Arabia Market**

[![Python](https://img.shields.io/badge/Python-3.9+-blue.svg)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.104+-green.svg)](https://fastapi.tiangolo.com)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Saudi Market](https://img.shields.io/badge/Market-Saudi%20Arabia-red.svg)](https://en.wikipedia.org/wiki/Saudi_Arabia)

## 🚀 Features

### Core Translation
- **Arabic ↔ English** real-time translation
- **Auto-language detection** (智能语言检测)
- **Google Translate API** integration
- **Message forwarding** with translation
- **Bulk translation** support

### WhatsApp Integration
- **WhatsApp Business API** native integration
- **Multi-language templates** (Arabic/English)
- **Conversation state management**
- **Media message support** (images, documents)

### Business Features
- **Pricing model** for Saudi market (SAR-based)
- **User balance management**
- **Usage analytics** and reporting
- **Multi-tier pricing** (Individual/Business/Enterprise)
- **VAT calculation** (15% Saudi VAT)

### Technical Features
- **Redis caching** for performance
- **Rate limiting** and security
- **Health monitoring** and metrics
- **Docker deployment** ready
- **Scalable architecture**

## 📋 Requirements

- Python 3.9+
- Redis 6.0+
- WhatsApp Business Account
- Google Cloud Translation API Key
- Domain with SSL (for webhooks)

## 🛠️ Quick Start

### 1. Installation
```bash
# Clone repository
git clone https://github.com/your-org/whatsapp-translator.git
cd whatsapp-translator

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configuration
```bash
# Copy environment template
cp .env.example .env

# Edit .env file with your credentials
nano .env
```

Required environment variables:
```env
WHATSAPP_API_TOKEN=your_whatsapp_token
WHATSAPP_BUSINESS_ACCOUNT_ID=your_account_id
GOOGLE_CLOUD_API_KEY=your_google_api_key
WEBHOOK_VERIFY_TOKEN=your_secure_token
REDIS_URL=redis://localhost:6379
```

### 3. Run Locally
```bash
# Start Redis
redis-server

# Start application
python main.py

# Or with uvicorn
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

### 4. Test
```bash
# Health check
curl http://localhost:8000/

# Test translation
curl -X POST http://localhost:8000/api/translate \
  -H "Content-Type: application/json" \
  -d '{"text": "مرحبا بك في السعودية", "target_language": "en"}'
```

## 📱 Usage

### Via WhatsApp
1. Send any Arabic or English text to the bot
2. Receive instant translation
3. Check balance with `/balance`
4. Top up with `/topup`

### Commands
```
/help - Show help message
/balance - Check your balance
/topup - Add credit to account
/lang - Set translation languages
/stats - Get usage statistics
```

### API Endpoints
- `POST /api/translate` - Translate text
- `GET /api/balance/{phone}` - Get user balance
- `POST /api/topup` - Add credit to account
- `GET /stats` - Service statistics
- `GET /webhook` - WhatsApp webhook verification
- `POST /webhook` - Handle WhatsApp messages

## 💰 Pricing Model

### Individual Plan
- **0.0001 SAR per character**
- 100,000 characters monthly limit
- Perfect for personal use

### Business Plan
- **0.00008 SAR per character** (20% discount)
- 1,000,000 characters monthly limit
- API access and priority support

### Enterprise Plan
- **0.00005 SAR per character** (50% discount)
- Unlimited characters
- Dedicated support and SLA

### Saudi Payment Methods
- SADAD Payment System
- Mada Cards
- STC Pay
- Bank Transfer
- Credit Cards (Visa/Mastercard)

## 🏗️ Architecture

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   WhatsApp      │    │   Translator    │    │   Google Cloud  │
│   Business API  │◄──►│   Service       │◄──►│   Translate API │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         ▼                       ▼                       ▼
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Webhook       │    │   Redis Cache   │    │   User Balance  │
│   Handler       │    │   & Session     │    │   Management    │
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

## 🐳 Docker Deployment

### Using Docker Compose
```bash
# Set environment variables
export WHATSAPP_API_TOKEN="your_token"
export WHATSAPP_BUSINESS_ACCOUNT_ID="your_account_id"
export GOOGLE_CLOUD_API_KEY="your_google_key"

# Start services
docker-compose up -d

# Check logs
docker-compose logs -f app
```

### Docker Compose Configuration
```yaml
version: '3.8'
services:
  redis:
    image: redis:7-alpine
    volumes:
      - redis_data:/data
  
  app:
    build: .
    ports:
      - "8000:8000"
    environment:
      - REDIS_URL=redis://redis:6379
      - WHATSAPP_API_TOKEN=${WHATSAPP_API_TOKEN}
    depends_on:
      - redis
```

## 🔧 Configuration

### WhatsApp Setup
1. Create Meta Business Account
2. Enable WhatsApp Business API
3. Generate API token
4. Configure webhook with your domain

### Google Cloud Setup
1. Create Google Cloud project
2. Enable Translation API
3. Create API key
4. Set up billing and quotas

### Saudi Market Configuration
- Set timezone to Asia/Riyadh
- Configure VAT calculation (15%)
- Enable Arabic RTL support
- Set up local payment gateways

## 📊 Monitoring

### Health Checks
```bash
# Application health
curl https://translator.example.sa/

# Redis health
redis-cli ping

# Database health
curl https://translator.example.sa/stats
```

### Logs
```bash
# Application logs
docker-compose logs app

# Redis logs
docker-compose logs redis

# Nginx logs (if using)
docker-compose logs nginx
```

### Metrics
- Active users count
- Translation volume
- Revenue tracking
- Error rates
- Response times

## 🔒 Security

### Implemented Security Features
- **HTTPS enforcement** for all endpoints
- **API rate limiting** (60 requests/minute)
- **Input validation** and sanitization
- **SQL injection prevention**
- **XSS protection**
- **CSRF protection**
- **Secure password hashing**
- **JWT authentication** for API

### Saudi Compliance
- **VAT calculation** (15%)
- **Data localization** in Saudi Arabia
- **SAMA compliance** for payments
- **Arabic language support**
- **Islamic calendar integration**

## 📈 Scaling

### Vertical Scaling
```bash
# Increase resources
docker-compose up --scale app=4
```

### Horizontal Scaling
```yaml
# Load balancer configuration
upstream app_servers {
    least_conn;
    server app1:8000;
    server app2:8000;
    server app3:8000;
    server app4:8000;
}
```

### Database Scaling
```bash
# Redis cluster setup
redis-cli --cluster create \
  node1:6379 node2:6379 node3:6379 \
  node4:6379 node5:6379 node6:6379 \
  --cluster-replicas 1
```

## 🧪 Testing

### Unit Tests
```bash
# Run tests
pytest tests/

# Test coverage
pytest --cov=app tests/
```

### Integration Tests
```bash
# Test WhatsApp integration
python tests/test_whatsapp.py

# Test translation service
python tests/test_translation.py
```

### Load Testing
```bash
# Simulate Saudi user load
locust -f load_test.py --users 1000 --spawn-rate 100
```

## 🤝 Contributing

1. Fork the repository
2. Create feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit changes (`git commit -m 'Add AmazingFeature'`)
4. Push to branch (`git push origin feature/AmazingFeature`)
5. Open Pull Request

### Development Setup
```bash
# Install development dependencies
pip install -r requirements-dev.txt

# Run tests
pytest

# Format code
black .
isort .

# Type checking
mypy .
```

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- [FastAPI](https://fastapi.tiangolo.com) - Modern web framework
- [Google Cloud Translation](https://cloud.google.com/translate) - Translation API
- [WhatsApp Business API](https://developers.facebook.com/docs/whatsapp) - Messaging platform
- [Redis](https://redis.io) - In-memory data store

## 📞 Support

### Technical Support
- **Email**: support@whatsapp-translator.sa
- **Phone**: +966 11 123 4567
- **Website**: https://translator.example.sa

### Business Inquiries
- **Email**: business@whatsapp-translator.sa
- **Phone**: +966 11 987 6543

### Documentation
- [API Documentation](https://translator.example.sa/docs)
- [User Guide](https://translator.example.sa/guide)
- [Developer Portal](https://developer.translator.example.sa)

---

## 🎯 Roadmap

### Phase 1: MVP (Current)
- [x] Arabic ↔ English translation
- [x] WhatsApp integration
- [x] Basic pricing model
- [x] User balance management

### Phase 2: Enhancement (Q2 2024)
- [ ] Additional language support
- [ ] Advanced analytics dashboard
- [ ] Bulk translation features
- [ ] Mobile app development

### Phase 3: Enterprise (Q3 2024)
- [ ] White-label solution
- [ ] Custom integration API
- [ ] Advanced security features
- [ ] Regional expansion

### Phase 4: AI Features (Q4 2024)
- [ ] AI-powered translation
- [ ] Voice message translation
- [ ] Image text extraction & translation
- [ ] Context-aware translation

---

**Built with ❤️ for the Saudi Arabia market** 🇸🇦

*Last Updated: February 2024*  
*Version: 1.0.0*