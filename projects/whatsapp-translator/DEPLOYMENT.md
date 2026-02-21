# WhatsApp Translator App - Deployment Guide
## Production Deployment for Saudi Arabia Market

---

## Prerequisites

### 1. System Requirements
- **Server**: Ubuntu 20.04+ / Debian 11+ (Recommended: 2GB RAM, 2 vCPU)
- **Database**: Redis 6.0+ (for caching and user data)
- **Python**: 3.9+ with pip
- **Domain**: SSL-enabled domain (HTTPS required for webhooks)
- **Firewall**: Ports 80, 443, 6379 open

### 2. API Accounts Required
1. **WhatsApp Business API** - Meta Developer Account
2. **Google Cloud Platform** - Translation API enabled
3. **Payment Gateway** - For Saudi market (STC Pay, Mada, SADAD)

### 3. Saudi-Specific Requirements
- **VAT Number**: Required for business registration
- **SAMA Compliance**: For payment processing
- **Arabic Support**: RTL text handling configured
- **Local Server**: Recommended for low latency

---

## Quick Start (5 Minutes)

### Step 1: Clone and Setup
```bash
# Clone the repository
git clone https://github.com/your-org/whatsapp-translator.git
cd whatsapp-translator

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### Step 2: Configure Environment
```bash
# Copy environment template
cp .env.example .env

# Edit configuration
nano .env
```

### Step 3: Run Locally
```bash
# Start the application
python main.py

# Or using uvicorn directly
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

### Step 4: Test
```bash
# Health check
curl http://localhost:8000/

# Test translation API
curl -X POST http://localhost:8000/api/translate \
  -H "Content-Type: application/json" \
  -d '{"text": "مرحبا بالعالم", "target_language": "en"}'
```

---

## Production Deployment

### Option A: Docker Deployment (Recommended)

#### 1. Create Dockerfile
```dockerfile
FROM python:3.9-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application
COPY . .

# Create non-root user
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD curl -f http://localhost:8000/ || exit 1

# Run application
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
```

#### 2. Create docker-compose.yml
```yaml
version: '3.8'

services:
  redis:
    image: redis:7-alpine
    command: redis-server --appendonly yes
    volumes:
      - redis_data:/data
    ports:
      - "6379:6379"
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 30s
      timeout: 10s
      retries: 3

  app:
    build: .
    ports:
      - "8000:8000"
    environment:
      - REDIS_URL=redis://redis:6379
      - WHATSAPP_API_TOKEN=${WHATSAPP_API_TOKEN}
      - WHATSAPP_BUSINESS_ACCOUNT_ID=${WHATSAPP_BUSINESS_ACCOUNT_ID}
      - GOOGLE_CLOUD_API_KEY=${GOOGLE_CLOUD_API_KEY}
      - WEBHOOK_VERIFY_TOKEN=${WEBHOOK_VERIFY_TOKEN}
    depends_on:
      redis:
        condition: service_healthy
    volumes:
      - ./logs:/app/logs
    restart: unless-stopped

  nginx:
    image: nginx:alpine
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx.conf:/etc/nginx/nginx.conf:ro
      - ./ssl:/etc/nginx/ssl:ro
      - ./logs/nginx:/var/log/nginx
    depends_on:
      - app
    restart: unless-stopped

volumes:
  redis_data:
```

#### 3. Create nginx.conf
```nginx
events {
    worker_connections 1024;
}

http {
    upstream app_servers {
        server app:8000;
    }

    server {
        listen 80;
        server_name translator.example.sa;
        
        # Redirect to HTTPS
        return 301 https://$server_name$request_uri;
    }

    server {
        listen 443 ssl http2;
        server_name translator.example.sa;

        # SSL certificates (Let's Encrypt)
        ssl_certificate /etc/nginx/ssl/fullchain.pem;
        ssl_certificate_key /etc/nginx/ssl/privkey.pem;
        
        ssl_protocols TLSv1.2 TLSv1.3;
        ssl_ciphers ECDHE-RSA-AES256-GCM-SHA512:DHE-RSA-AES256-GCM-SHA512;
        ssl_prefer_server_ciphers off;

        # Security headers
        add_header X-Frame-Options DENY;
        add_header X-Content-Type-Options nosniff;
        add_header X-XSS-Protection "1; mode=block";

        # Gzip compression
        gzip on;
        gzip_vary on;
        gzip_min_length 1024;
        gzip_types text/plain text/css text/xml text/javascript application/json application/javascript application/xml+rss application/atom+xml image/svg+xml;

        # Proxy to FastAPI app
        location / {
            proxy_pass http://app_servers;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
            
            # WebSocket support
            proxy_http_version 1.1;
            proxy_set_header Upgrade $http_upgrade;
            proxy_set_header Connection "upgrade";
            
            # Timeouts
            proxy_connect_timeout 60s;
            proxy_send_timeout 60s;
            proxy_read_timeout 60s;
        }

        # Static files (if any)
        location /static/ {
            alias /app/static/;
            expires 1y;
            add_header Cache-Control "public, immutable";
        }
    }
}
```

#### 4. Deploy with Docker Compose
```bash
# Set environment variables
export WHATSAPP_API_TOKEN="your_token"
export WHATSAPP_BUSINESS_ACCOUNT_ID="your_account_id"
export GOOGLE_CLOUD_API_KEY="your_google_key"
export WEBHOOK_VERIFY_TOKEN="your_verify_token"

# Build and deploy
docker-compose up -d

# Check logs
docker-compose logs -f app

# Check health
curl https://translator.example.sa/
```

### Option B: Manual Server Deployment

#### 1. Server Setup (Ubuntu 22.04)
```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install Python and Redis
sudo apt install -y python3-pip python3-venv redis-server nginx certbot

# Configure Redis
sudo systemctl enable redis-server
sudo systemctl start redis-server

# Configure firewall
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw --force enable
```

#### 2. Application Setup
```bash
# Create application directory
sudo mkdir -p /opt/whatsapp-translator
sudo chown $USER:$USER /opt/whatsapp-translator
cd /opt/whatsapp-translator

# Clone repository
git clone https://github.com/your-org/whatsapp-translator.git .
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Configure environment
cp .env.example .env
nano .env  # Edit with your credentials
```

#### 3. Systemd Service
Create `/etc/systemd/system/whatsapp-translator.service`:
```ini
[Unit]
Description=WhatsApp Translator Service
After=network.target redis-server.service

[Service]
Type=simple
User=www-data
Group=www-data
WorkingDirectory=/opt/whatsapp-translator
Environment="PATH=/opt/whatsapp-translator/venv/bin"
ExecStart=/opt/whatsapp-translator/venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 4
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

#### 4. Enable and Start
```bash
sudo systemctl daemon-reload
sudo systemctl enable whatsapp-translator
sudo systemctl start whatsapp-translator
sudo systemctl status whatsapp-translator
```

#### 5. Nginx Configuration
Create `/etc/nginx/sites-available/whatsapp-translator`:
```nginx
server {
    listen 80;
    server_name translator.example.sa;
    
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

#### 6. SSL with Let's Encrypt
```bash
sudo ln -s /etc/nginx/sites-available/whatsapp-translator /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx

# Get SSL certificate
sudo certbot --nginx -d translator.example.sa
```

---

## WhatsApp Business API Setup

### 1. Create Meta Business Account
1. Go to [Meta Business Suite](https://business.facebook.com)
2. Create Business Account → WhatsApp → Get Started
3. Verify business (requires Saudi business registration)

### 2. Configure WhatsApp API
```bash
# Get API credentials
# 1. System User → Permissions → whatsapp_business_messaging
# 2. Generate API Token
# 3. Note Business Account ID
```

### 3. Configure Webhook
In Meta App Dashboard:
1. **Settings** → **Configuration**
2. **Webhooks** → **Edit**
3. Configure:
   - **Callback URL**: `https://translator.example.sa/webhook`
   - **Verify Token**: (from .env file)
   - **Subscribe to**: `messages`
4. **Verify and Save**

### 4. Test WhatsApp Integration
```bash
# Send test message via API
curl -X POST "https://graph.facebook.com/v18.0/{phone-number-id}/messages" \
  -H "Authorization: Bearer {access-token}" \
  -H "Content-Type: application/json" \
  -d '{
    "messaging_product": "whatsapp",
    "to": "966512345678",
    "type": "text",
    "text": {
      "body": "Test message from WhatsApp Translator"
    }
  }'
```

---

## Google Cloud Translation API Setup

### 1. Enable Translation API
```bash
# Create Google Cloud Project
gcloud projects create whatsapp-translator-sa

# Enable Translation API
gcloud services enable translate.googleapis.com

# Create Service Account
gcloud iam service-accounts create translator-service \
  --display-name="WhatsApp Translator Service"

# Grant permissions
gcloud projects add-iam-policy-binding whatsapp-translator-sa \
  --member="serviceAccount:translator-service@whatsapp-translator-sa.iam.gserviceaccount.com" \
  --role="roles/cloudtranslate.user"

# Create API Key
gcloud alpha services api-keys create \
  --display-name="WhatsApp Translator API Key"
```

### 2. Configure Quotas for Saudi Market
```bash
# Set daily quotas (prevent overage)
gcloud services quota update translate.googleapis.com \
  --consumer=projects/whatsapp-translator-sa \
  --metric=translate.googleapis.com/characters \
  --unit=1/d \
  --value=10000000  # 10M chars/day
```

---

## Database Setup (Redis)

### 1. Production Redis Configuration
```bash
# Edit Redis config
sudo nano /etc/redis/redis.conf

# Important settings:
maxmemory 1gb
maxmemory-policy allkeys-lru
appendonly yes
appendfsync everysec
requirepass "your_secure_password"
```

### 2. Redis Persistence
```bash
# Create backup script
sudo nano /usr/local/bin/redis-backup.sh
```

```bash
#!/bin/bash
# Redis backup script
BACKUP_DIR="/var/backups/redis"
DATE=$(date +%Y%m%d_%H%M%S)
sudo redis-cli SAVE
sudo cp /var/lib/redis/dump.rdb "$BACKUP_DIR/dump_$DATE.rdb"
find "$BACKUP_DIR" -name "*.rdb" -mtime +7 -delete
```

### 3. Redis Monitoring
```bash
# Install redis-tools
sudo apt install redis-tools

# Monitor performance
redis-cli INFO
redis-cli --latency
redis-cli --bigkeys
```

---

## Monitoring & Logging

### 1. Application Logs
```bash
# View logs
sudo journalctl -u whatsapp-translator -f

# Log rotation
sudo nano /etc/logrotate.d/whatsapp-translator
```

### 2. Health Monitoring
Create `/opt/whatsapp-translator/health_check.py`:
```python
#!/usr/bin/env python3
import requests
import sys

def health_check():
    try:
        response = requests.get("http://localhost:8000/", timeout=5)
        if response.status_code == 200:
            print("✅ Application healthy")
            return 0
        else:
            print(f"❌ Application unhealthy: {response.status_code}")
            return 1
    except Exception as e:
        print(f"❌ Health check failed: {e}")
        return 1

if __name__ == "__main__":
    sys.exit(health_check())
```

### 3. Prometheus Metrics (Optional)
Add to `main.py`:
```python
from prometheus_fastapi_instrumentator import Instrumentator
Instrumentator().instrument(app).expose(app)
```

---

## Backup Strategy

### 1. Database Backups
```bash
# Daily Redis backup
0 2 * * * /usr/local/bin/redis-backup.sh

# Backup to cloud (AWS S3, Google Cloud Storage)
0 3 * * * aws s3 cp /var/backups/redis/ s3://your-bucket/redis-backups/ --recursive
```

### 2. Configuration Backups
```bash
# Backup configuration files
tar -czf /var/backups/config/whatsapp-translator-config-$(date +%Y%m%d).tar.gz \
  /opt/whatsapp-translator/.env \
  /etc/nginx/sites-available/whatsapp-translator \
  /etc/systemd/system/whatsapp-translator.service
```

### 3. Disaster Recovery
```bash
# Recovery script
#!/bin/bash
# 1. Restore Redis
sudo systemctl stop redis-server
sudo cp /var/backups/redis/dump_latest.rdb /var/lib/redis/dump.rdb
sudo systemctl start redis-server

# 2. Restore application
cd /opt/whatsapp-translator
git pull
source venv/bin/activate
pip install -r requirements.txt

# 3. Restart services
sudo systemctl restart whatsapp-translator
sudo systemctl restart nginx
```

---

## Security Configuration

### 1. SSL/TLS Configuration
```nginx
# Strong SSL configuration
ssl_protocols TLSv1.2 TLSv1.3;
ssl_ciphers ECDHE-RSA-AES256-GCM-SHA512:DHE-RSA-AES256-GCM-SHA512;
ssl_ecdh_curve secp384r1;
ssl_prefer_server_ciphers off;
ssl_session_cache shared:SSL:10m;
ssl_session_tickets off;
ssl_stapling on;
ssl_stapling_verify on;
```

### 2. Rate Limiting
```python
# In main.py
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(429, _rate_limit_exceeded_handler)

@app.post("/api/translate")
@limiter.limit("60/minute")
async def api_translate(request: TranslationRequest):
    # ...
```

### 3. Saudi Data Localization
```bash
# Ensure data stays in Saudi Arabia
# Configure cloud provider region
gcloud config set compute/region me-west1  # Saudi region
```

---

## Scaling for Saudi Market

### 1. Horizontal Scaling
```yaml
# docker-compose.scale.yml
version: '3.8'
services:
  app:
    deploy:
      replicas: 4
      resources:
        limits:
          cpus: '1'
          memory: 1G
    environment:
      - REDIS_URL=redis://redis:6379
```

### 2. Load Balancer Configuration
```nginx
# nginx load balancer
upstream app_servers {
    least_conn;
    server app1:8000;
    server app2:8000;
    server app3:8000;
    server app4:8000;
    
    # Health checks
    check interval=3000 rise=2 fall=3 timeout=1000;
}
```

### 3. Database Scaling
```bash
# Redis Cluster for high availability
redis-cli --cluster create \
  192.168.1.101:6379 192.168.1.102:6379 192.168.1.103:6379 \
  192.168.1.104:6379 192.168.1.105:6379 192.168.1.106:6379 \
  --cluster-replicas 1
```

---

## Saudi Market Specific Configuration

### 1. Timezone Configuration
```bash
# Set Saudi timezone
sudo timedatectl set-timezone Asia/Riyadh

# In application
import pytz
saudi_tz = pytz.timezone('Asia/Riyadh')
```

### 2. Arabic RTL Support
```python
# Configure for Arabic text
def format_arabic_text(text: str, is_arabic: bool) -> str:
    if is_arabic:
        # Add RTL markers
        return f"\u202B{text}\u202C"
    return text
```

### 3. Saudi Holidays Integration
```python
# Saudi holiday calendar
SAUDI_HOLIDAYS = {
    "2024-09-23": "Saudi National Day",
    # Add other Islamic holidays
}
```

### 4. VAT Calculation
```python
def calculate_vat(amount: float, vat_rate: float = 0.15) -> dict:
    """Calculate VAT for Saudi Arabia."""
    vat_amount = amount * vat_rate
    total = amount + vat_amount
    return {
        "subtotal": amount,
        "vat_rate": vat_rate,
        "vat_amount": vat_amount,
        "total": total
    }
```

---

## Testing Before Go-Live

### 1. Functional Testing
```bash
# Test all endpoints
./test_endpoints.sh

# Test WhatsApp integration
python test_whatsapp.py

# Test translation accuracy
python test_translation.py --language ar
```

### 2. Load Testing
```bash
# Simulate Saudi user load
locust -f load_test.py --users 1000 --spawn-rate 100 --host https://translator.example.sa
```

### 3. Security Testing
```bash
# Run security scan
npm audit
pip-audit
sudo lynis audit system

# SSL test
sslscan translator.example.sa
```

### 4. Compliance Testing
```bash
# Check Saudi compliance
# - VAT calculation correct
# - Arabic text rendering
# - Payment methods working
# - Data localization verified
```

---

## Go-Live Checklist

### ✅ Pre-Launch
- [ ] Domain configured with SSL
- [ ] WhatsApp Business API verified
- [ ] Google Cloud API enabled with quotas
- [ ] Redis database populated with test data
- [ ] All environment variables set
- [ ] Backup system tested
- [ ] Monitoring configured
- [ ] Load testing completed
- [ ] Security audit passed

### ✅ Launch Day
- [ ] DNS propagated
- [ ] Services running
- [ ] Webhook verified with Meta
- [ ] Test transactions working
- [ ] Support team ready
- [ ] Marketing materials live
- [ ] Analytics tracking enabled

### ✅ Post-Launch
- [ ] Monitor error rates
- [ ] Check user signups
- [ ] Verify payment processing
- [ ] Review server metrics
- [ ] Gather user feedback
- [ ] Plan first updates

---

## Troubleshooting

### Common Issues

#### 1. WhatsApp Webhook Not Verified
```bash
# Check webhook configuration
curl "https://translator.example.sa/webhook?hub.verify_token=YOUR_TOKEN&hub.challenge=test"

# Verify Meta dashboard settings
```

#### 2. Translation API Errors
```bash
# Check Google Cloud quota
gcloud services quota list --service=translate.googleapis.com

# Test API key
curl -X POST "https://translation.googleapis.com/language/translate/v2?key=YOUR_KEY&q=hello&target=ar"
```

#### 3. Redis Connection Issues
```bash
# Test Redis connection
redis-cli -h localhost -p 6379 ping

# Check Redis logs
sudo journalctl -u redis-server -f
```

#### 4. Performance Issues
```bash
# Monitor server resources
htop
iftop
iotop

# Check application logs
sudo journalctl -u whatsapp-translator --since "1 hour ago"
```

---

## Support & Maintenance

### 1. Regular Maintenance Tasks
```bash
# Daily
- Check error logs
- Monitor server health
- Verify backups

# Weekly
- Update dependencies
- Clean old logs
- Review metrics

# Monthly
- Security updates
- Performance review
- Cost optimization
```

### 2. Update Procedure
```bash
# 1. Backup current version
git tag v$(date +%Y%m%d)
git push --tags

# 2. Pull updates
git pull origin main

# 3. Update dependencies
source venv/bin/activate
pip install -r requirements.txt --upgrade

# 4. Restart service
sudo systemctl restart whatsapp-translator

# 5. Verify
curl https://translator.example.sa/
```

### 3. Rollback Procedure
```bash
# If update fails
git checkout v20240219  # Previous stable tag
sudo systemctl restart whatsapp-translator
```

---

## Contact & Support

### Technical Support
- **Email**: tech@whatsapp-translator.sa
- **Phone**: +966 11 123 4567 (Tech Support)
- **Emergency**: +966 55 123 4567 (24/7)

### Business Inquiries
- **Email**: business@whatsapp-translator.sa
- **Phone**: +966 11 987 6543

### Documentation
- **API Docs**: https://translator.example.sa/docs
- **User Guide**: https://translator.example.sa/guide
- **Developer Portal**: https://developer.translator.example.sa

---

*Last Updated: February 2024*
*Version: 1.0.0*
*For Saudi Arabia Market*