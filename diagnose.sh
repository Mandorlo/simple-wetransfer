#!/bin/bash

# WeTransfer Clone Diagnostic Script
# This script checks the health and configuration of the file sharing service

# Don't exit on errors - we want to collect all diagnostics
# set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m' # No Color

# Configuration
SERVICE_NAME="wetransfer.service"
DATA_DIR="$HOME/.wetransfer-clone"
ENV_FILE="$DATA_DIR/.env"
LOG_FILE="$DATA_DIR/service.log"
REQUIRED_PORTS=(443 8443 10000)

# Counters
ERRORS=0
WARNINGS=0
SUCCESS=0

echo -e "${BOLD}${BLUE}========================================${NC}"
echo -e "${BOLD}${BLUE}WeTransfer Clone - System Diagnostic${NC}"
echo -e "${BOLD}${BLUE}========================================${NC}\n"

# Function to print status messages
print_check() {
    echo -e "${CYAN}[CHECK]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[✓ OK]${NC} $1"
    ((SUCCESS++))
}

print_error() {
    echo -e "${RED}[✗ ERROR]${NC} $1"
    ((ERRORS++))
}

print_warning() {
    echo -e "${YELLOW}[⚠ WARN]${NC} $1"
    ((WARNINGS++))
}

print_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

print_fix() {
    echo -e "${CYAN}  → Fix:${NC} $1"
}

echo -e "${BOLD}1. System Requirements${NC}"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

# Check OS
print_check "Operating System"
if [[ "$OSTYPE" == "linux-gnu"* ]]; then
    print_success "Linux detected"
else
    print_warning "Not running on Linux (detected: $OSTYPE)"
fi

# Check Python version
print_check "Python version"
if command -v python3 &> /dev/null; then
    PYTHON_VERSION=$(python3 --version 2>&1 | cut -d' ' -f2)
    PYTHON_MAJOR=$(echo $PYTHON_VERSION | cut -d'.' -f1)
    PYTHON_MINOR=$(echo $PYTHON_VERSION | cut -d'.' -f2)
    
    if [ "$PYTHON_MAJOR" -ge 3 ] && [ "$PYTHON_MINOR" -ge 11 ]; then
        print_success "Python $PYTHON_VERSION (>= 3.11 required)"
    else
        print_error "Python $PYTHON_VERSION found, but 3.11+ required"
        print_fix "sudo apt update && sudo apt install python3.11 python3.11-venv"
    fi
else
    print_error "Python 3 not found"
    print_fix "sudo apt update && sudo apt install python3.11 python3.11-venv"
fi

# Check uv
print_check "uv package manager"
if command -v uv &> /dev/null; then
    UV_VERSION=$(uv --version 2>&1 | head -1)
    print_success "uv installed ($UV_VERSION)"
else
    print_error "uv not found"
    print_fix "curl -LsSf https://astral.sh/uv/install.sh | sh"
fi

echo -e "\n${BOLD}2. Tailscale Configuration${NC}"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

# Check Tailscale installation
print_check "Tailscale installation"
if command -v tailscale &> /dev/null; then
    TS_VERSION=$(tailscale version | head -1)
    print_success "Tailscale installed ($TS_VERSION)"
else
    print_error "Tailscale not found"
    print_fix "curl -fsSL https://tailscale.com/install.sh | sh"
fi

# Check Tailscale connection
print_check "Tailscale connection status"
if tailscale status &> /dev/null; then
    print_success "Tailscale is connected"
    
    # Get hostname
    HOSTNAME=$(tailscale status --json 2>/dev/null | grep -o '"DNSName":"[^"]*"' | cut -d'"' -f4 | sed 's/\.$//' || echo "unknown")
    print_info "Tailscale hostname: ${BOLD}$HOSTNAME${NC}"
else
    print_error "Tailscale is not connected"
    print_fix "sudo tailscale up"
fi

# Check Tailscale Funnel configuration
print_check "Tailscale Funnel status"
FUNNEL_OUTPUT=$(tailscale funnel status 2>&1)
if echo "$FUNNEL_OUTPUT" | grep -q "No serve config"; then
    print_warning "Tailscale Funnel is not configured"
    print_fix "Run: sudo tailscale funnel --bg 8443"
elif echo "$FUNNEL_OUTPUT" | grep -q "Funnel on"; then
    print_success "Tailscale Funnel is active"
    
    # Extract the public URL
    FUNNEL_URL=$(echo "$FUNNEL_OUTPUT" | grep -oP 'https://[^\s]+' | head -1)
    if [ ! -z "$FUNNEL_URL" ]; then
        print_info "Public URL: ${BOLD}$FUNNEL_URL${NC}"
    fi
    
    # Check which port is configured
    CONFIGURED_PORT=$(echo "$FUNNEL_OUTPUT" | grep -oP 'http://127.0.0.1:\K\d+' | head -1)
    if [ ! -z "$CONFIGURED_PORT" ]; then
        if [[ " ${REQUIRED_PORTS[@]} " =~ " ${CONFIGURED_PORT} " ]]; then
            print_success "Funnel port $CONFIGURED_PORT is valid (443, 8443, or 10000)"
        else
            print_error "Funnel port $CONFIGURED_PORT is not allowed (must be 443, 8443, or 10000)"
            print_fix "sudo tailscale funnel reset && sudo tailscale funnel --bg 8443"
        fi
    fi
else
    print_warning "Unable to determine Funnel status"
    echo "$FUNNEL_OUTPUT"
fi

# Check MagicDNS
print_check "MagicDNS status"
if tailscale status --json 2>/dev/null | grep -q '"MagicDNSSuffix"'; then
    print_success "MagicDNS appears to be enabled"
else
    print_warning "Cannot verify MagicDNS status"
    print_fix "Enable MagicDNS at: https://login.tailscale.com/admin/dns"
fi

echo -e "\n${BOLD}3. Service Status${NC}"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

# Check systemd service
print_check "systemd service status"
if systemctl is-active --quiet "$SERVICE_NAME"; then
    print_success "Service $SERVICE_NAME is running"
    
    # Check how long it's been running
    UPTIME=$(systemctl show -p ActiveEnterTimestamp "$SERVICE_NAME" | cut -d= -f2)
    if [ ! -z "$UPTIME" ]; then
        print_info "Service started: $UPTIME"
    fi
else
    print_error "Service $SERVICE_NAME is not running"
    print_fix "sudo systemctl start $SERVICE_NAME"
fi

# Check if service is enabled
print_check "systemd service enabled on boot"
if systemctl is-enabled --quiet "$SERVICE_NAME" 2>/dev/null; then
    print_success "Service is enabled (will start on boot)"
else
    print_warning "Service is not enabled for automatic startup"
    print_fix "sudo systemctl enable $SERVICE_NAME"
fi

# Check for recent service failures
print_check "Recent service failures"
FAILURES=$(journalctl -u "$SERVICE_NAME" --since "1 hour ago" | grep -c "Failed" || echo "0")
if [ "$FAILURES" -eq 0 ]; then
    print_success "No failures in the last hour"
else
    print_warning "Found $FAILURES failure(s) in the last hour"
    print_fix "Check logs: journalctl -u $SERVICE_NAME -n 50"
fi

echo -e "\n${BOLD}4. Network & Ports${NC}"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

# Check which port the service is listening on
print_check "Service listening port"
LISTENING_PORT=$(sudo netstat -tlnp 2>/dev/null | grep python3 | grep -oP '127.0.0.1:\K\d+' | head -1)
if [ ! -z "$LISTENING_PORT" ]; then
    if [[ " ${REQUIRED_PORTS[@]} " =~ " ${LISTENING_PORT} " ]]; then
        print_success "Service listening on port $LISTENING_PORT (Funnel-compatible)"
    else
        print_error "Service listening on port $LISTENING_PORT (not Funnel-compatible)"
        print_fix "Port must be 443, 8443, or 10000. Update .env file and restart service"
    fi
else
    print_error "Service not listening on any port"
    print_fix "Check service logs: tail -50 $LOG_FILE"
fi

# Check if the service responds locally
print_check "HTTP service health check"
if curl -s -f http://127.0.0.1:${LISTENING_PORT:-8443}/health > /dev/null 2>&1; then
    HEALTH_RESPONSE=$(curl -s http://127.0.0.1:${LISTENING_PORT:-8443}/health)
    print_success "Service is responding: $HEALTH_RESPONSE"
else
    print_error "Service is not responding to health checks"
    print_fix "Check service logs: tail -50 $LOG_FILE"
fi

# Check if Funnel URL is accessible
if [ ! -z "$FUNNEL_URL" ]; then
    print_check "Public URL accessibility"
    if curl -s -f -m 5 "$FUNNEL_URL" > /dev/null 2>&1; then
        print_success "Public URL is accessible"
    else
        print_warning "Public URL is not accessible (might be DNS propagation delay)"
        print_fix "Wait up to 10 minutes for DNS propagation, or check Funnel configuration"
    fi
fi

echo -e "\n${BOLD}5. Configuration Files${NC}"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

# Check data directory
print_check "Data directory"
if [ -d "$DATA_DIR" ]; then
    print_success "Data directory exists: $DATA_DIR"
    
    # Check permissions
    if [ -r "$DATA_DIR" ] && [ -w "$DATA_DIR" ] && [ -x "$DATA_DIR" ]; then
        print_success "Data directory has correct permissions"
    else
        print_warning "Data directory permissions may be incorrect"
        print_fix "chmod 755 $DATA_DIR"
    fi
else
    print_error "Data directory not found: $DATA_DIR"
    print_fix "mkdir -p $DATA_DIR && chmod 755 $DATA_DIR"
fi

# Check .env file
print_check "Environment configuration file"
if [ -f "$ENV_FILE" ]; then
    print_success ".env file exists: $ENV_FILE"
    
    # Check port configuration
    if grep -q "WETRANSFER_PORT" "$ENV_FILE"; then
        ENV_PORT=$(grep "WETRANSFER_PORT" "$ENV_FILE" | grep -v '^#' | cut -d'=' -f2 | tr -d ' ' | tr -d '\r')
        if [ ! -z "$ENV_PORT" ] && [[ " ${REQUIRED_PORTS[@]} " =~ " ${ENV_PORT} " ]]; then
            print_success "Configured port $ENV_PORT is valid"
        elif [ ! -z "$ENV_PORT" ]; then
            print_error "Configured port $ENV_PORT is not Funnel-compatible"
            print_fix "Edit $ENV_FILE and set WETRANSFER_PORT to 8443"
        else
            print_warning "WETRANSFER_PORT not set in .env (using default)"
        fi
    else
        print_warning "WETRANSFER_PORT not set in .env (using default)"
    fi
else
    print_warning ".env file not found"
    print_fix "cp .env.example $ENV_FILE"
fi

# Check shares.json
print_check "Shares database"
SHARES_FILE="$DATA_DIR/shares.json"
if [ -f "$SHARES_FILE" ]; then
    SHARE_COUNT=$(cat "$SHARES_FILE" | grep -o '"id"' | wc -l)
    print_success "Shares database exists ($SHARE_COUNT share(s))"
else
    print_info "No shares database yet (will be created on first share)"
fi

# Check log file
print_check "Service log file"
if [ -f "$LOG_FILE" ]; then
    LOG_SIZE=$(du -h "$LOG_FILE" | cut -f1)
    print_success "Log file exists: $LOG_FILE ($LOG_SIZE)"
    
    # Check for recent errors
    RECENT_ERRORS=$(tail -100 "$LOG_FILE" 2>/dev/null | grep -c "ERROR" 2>/dev/null || echo "0")
    RECENT_ERRORS=$(echo "$RECENT_ERRORS" | tr -d '\r\n' | tr -d ' ')
    if [ ! -z "$RECENT_ERRORS" ] && [ "$RECENT_ERRORS" -gt 0 ] 2>/dev/null; then
        print_warning "Found $RECENT_ERRORS error(s) in recent logs"
        print_fix "View errors: tail -100 $LOG_FILE | grep ERROR"
    fi
else
    print_info "No log file yet (will be created when service runs)"
fi

echo -e "\n${BOLD}6. Disk Space & Resources${NC}"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

# Check disk space
print_check "Disk space"
DISK_USAGE=$(df -h "$DATA_DIR" | tail -1 | awk '{print $5}' | tr -d '%' | tr -d '\r')
if [ ! -z "$DISK_USAGE" ] && [ "$DISK_USAGE" -eq "$DISK_USAGE" ] 2>/dev/null; then
    if [ "$DISK_USAGE" -lt 80 ]; then
        print_success "Disk usage: ${DISK_USAGE}% (healthy)"
    elif [ "$DISK_USAGE" -lt 90 ]; then
        print_warning "Disk usage: ${DISK_USAGE}% (getting full)"
    else
        print_error "Disk usage: ${DISK_USAGE}% (critically full)"
        print_fix "Clean up old shares or free up disk space"
    fi
else
    print_warning "Could not determine disk usage"
fi

# Check shares directory size
if [ -d "$DATA_DIR/shares" ]; then
    SHARES_SIZE=$(du -sh "$DATA_DIR/shares" 2>/dev/null | cut -f1)
    print_info "Shares directory size: $SHARES_SIZE"
fi

echo -e "\n${BOLD}7. Quick Tests${NC}"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

# Test CLI command availability
print_check "CLI command availability"
if command -v share &> /dev/null || command -v wetransfer-service &> /dev/null; then
    print_success "CLI commands are available"
else
    print_warning "CLI commands not found in PATH"
    print_info "Use: uv run share <command>"
fi

# Summary
echo -e "\n${BOLD}${BLUE}========================================${NC}"
echo -e "${BOLD}${BLUE}Diagnostic Summary${NC}"
echo -e "${BOLD}${BLUE}========================================${NC}"
echo -e "${GREEN}✓ Passed:${NC} $SUCCESS"
echo -e "${YELLOW}⚠ Warnings:${NC} $WARNINGS"
echo -e "${RED}✗ Errors:${NC} $ERRORS"

if [ "$ERRORS" -eq 0 ] && [ "$WARNINGS" -eq 0 ]; then
    echo -e "\n${GREEN}${BOLD}All checks passed! System is healthy.${NC}"
    exit 0
elif [ "$ERRORS" -eq 0 ]; then
    echo -e "\n${YELLOW}${BOLD}System is functional but has warnings.${NC}"
    echo -e "Review the warnings above and apply suggested fixes if needed."
    exit 0
else
    echo -e "\n${RED}${BOLD}System has errors that need attention.${NC}"
    echo -e "Review the errors above and apply the suggested fixes."
    exit 1
fi
