#!/bin/bash

# WhatsApp Translator App - Setup Script
# For Saudi Arabia Market Deployment

set -e  # Exit on error

echo "╔══════════════════════════════════════════════════════════╗"
echo "║        WhatsApp Translator App - Setup Script           ║"
echo "║          Arabic ↔ English Translation Service            ║"
echo "╚══════════════════════════════════════════════════════════╝"
echo ""

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

print_step() {
    echo -e "${BLUE}[STEP]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if running as root
if [ "$EUID" -eq 0 ]; then 
    print_warning "Running as root. It's recommended to run as a regular user."
    read -p "Continue as root? (y/N): " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 1
    fi
fi

# Check Python version
print_step "Checking Python version..."
python_version=$(python3 --version 2>&1 | cut -d' ' -f2)
python_major=$(echo $python_version | cut -d. -f1)
python_minor=$(echo $python_version | cut -d. -f2)

if [ "$python_major" -lt 3 ] || ([ "$python_major" -eq 3 ] && [ "$python_minor" -lt 9 ]); then
    print_error "Python 3.9 or higher is required. Found Python $python_version"
    exit 1
else
    print_success "Python $python_version detected"
fi

# Check Redis
print_step "Checking Redis..."
if command -v redis-cli &> /dev/null; then
    redis_version=$(redis-cli --version | cut -d' ' -f2)
    print_success "Redis $redis_version detected"
    
    # Check if Redis is running
    if redis-cli ping &> /dev/null; then
        print_success "Redis is running"
    else
        print_warning "Redis is not running. Starting Redis..."
        sudo systemctl start redis-server 2>/dev/null || \
        sudo service redis start 2>/dev/null || \
        print_warning "Could not start Redis. Please start it manually."
    fi
else
    print_warning "Redis not found. Installing Redis..."
    
    # Detect OS
    if [ -f /etc/os-release ]; then
        . /etc/os-release
        OS=$ID
    else
        OS=$(uname -s)
    fi
    
    case $OS in
        ubuntu|debian)
            sudo apt update
            sudo apt install -y redis-server
            sudo systemctl enable redis-server
            sudo systemctl start redis-server
            ;;
        centos|rhel|fedora)
            sudo yum install -y redis
            sudo systemctl enable redis
            sudo systemctl start redis
            ;;
        *)
            print_error "Unsupported OS: $OS"
            print_warning "Please install Redis manually: https://redis.io/download"
            ;;
    esac
fi

# Create virtual environment
print_step "Setting up Python virtual environment..."
if [ ! -d "venv" ]; then
    python3 -m venv venv
    print_success "Virtual environment created"
else
    print_success "Virtual environment already exists"
fi

# Activate virtual environment
source venv/bin/activate

# Install Python dependencies
print_step "Installing Python dependencies..."
pip install --upgrade pip
pip install -r requirements.txt
print_success "Dependencies installed"

# Setup environment file
print_step "Setting up environment configuration..."
if [ ! -f ".env" ]; then
    if [ -f ".env.example" ]; then
        cp .env.example .env
        print_success "Created .env file from template"
        print_warning "Please edit .env file with your API credentials:"
        echo "  - WhatsApp Business API Token"
        echo "  - Google Cloud Translation API Key"
        echo "  - Redis password (if changed)"
    else
        print_error ".env.example not found"
        exit 1
    fi
else
    print_success ".env file already exists"
fi

# Create necessary directories
print_step "Creating necessary directories..."
mkdir -p logs backups uploads static
print_success "Directories created"

# Set permissions
print_step "Setting permissions..."
chmod +x main.py test_translation.py
print_success "Permissions set"

# Test the installation
print_step "Testing installation..."
if python3 -c "import fastapi, redis, httpx" &> /dev/null; then
    print_success "All Python packages installed correctly"
else
    print_error "Some packages failed to install"
    exit 1
fi

# Run quick tests
print_step "Running quick tests..."
if python3 test_translation.py 2>&1 | grep -q "Test Suite Complete"; then
    print_success "Tests passed"
else
    print_warning "Some tests failed or couldn't run completely"
    print_warning "This might be normal if the server isn't running"
fi

# Create systemd service file (optional)
print_step "Creating systemd service file (optional)..."
if [ "$EUID" -eq 0 ]; then
    cat > /etc/systemd/system/whatsapp-translator.service << EOF
[Unit]
Description=WhatsApp Translator Service
After=network.target redis-server.service

[Service]
Type=simple
User=$SUDO_USER
Group=$SUDO_USER
WorkingDirectory=$(pwd)
Environment="PATH=$(pwd)/venv/bin"
ExecStart=$(pwd)/venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 4
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF
    
    print_success "Systemd service file created"
    echo ""
    echo "To enable and start the service:"
    echo "  sudo systemctl daemon-reload"
    echo "  sudo systemctl enable whatsapp-translator"
    echo "  sudo systemctl start whatsapp-translator"
else
    print_warning "Not running as root, skipping systemd setup"
fi

# Display next steps
echo ""
echo "╔══════════════════════════════════════════════════════════╗"
echo "║                    Setup Complete!                       ║"
echo "╚══════════════════════════════════════════════════════════╝"
echo ""
echo "Next steps:"
echo ""
echo "1. Edit the .env file with your API credentials:"
echo "   nano .env"
echo ""
echo "2. Start the application:"
echo "   source venv/bin/activate"
echo "   python main.py"
echo ""
echo "3. Or use Docker (if installed):"
echo "   docker-compose up -d"
echo ""
echo "4. Configure WhatsApp Business API:"
echo "   - Get API token from Meta Business Suite"
echo "   - Configure webhook: https://your-domain.com/webhook"
echo "   - Set verify token from .env file"
echo ""
echo "5. Test the service:"
echo "   curl http://localhost:8000/"
echo "   python test_translation.py"
echo ""
echo "6. For production deployment, see DEPLOYMENT.md"
echo ""
echo "Need help? Check the documentation:"
echo "  - README.md - Quick start guide"
echo "  - DEPLOYMENT.md - Production deployment"
echo "  - PRICING.md - Pricing model for Saudi market"
echo ""
echo "Support: support@whatsapp-translator.sa"
echo ""

# Ask to start the service
read -p "Start the WhatsApp Translator service now? (y/N): " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    print_step "Starting WhatsApp Translator service..."
    source venv/bin/activate
    python main.py
fi