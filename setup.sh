#!/bin/bash

# WeTransfer Clone Setup Script for Raspberry Pi
# This script automates the installation and configuration of the file sharing service

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
PROJECT_DIR="$HOME/wetransfer-clone"
SERVICE_NAME="wetransfer.service"
SERVICE_FILE="/etc/systemd/system/$SERVICE_NAME"

echo -e "${BLUE}======================================${NC}"
echo -e "${BLUE}WeTransfer Clone Setup for Raspberry Pi${NC}"
echo -e "${BLUE}======================================${NC}\n"

# Function to print status messages
print_status() {
    echo -e "${BLUE}==>${NC} $1"
}

print_success() {
    echo -e "${GREEN}✓${NC} $1"
}

print_error() {
    echo -e "${RED}✗${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}⚠${NC} $1"
}

# Function to confirm user action
confirm() {
    local prompt="$1"
    local response
    
    read -p "$(echo -e ${YELLOW}$prompt${NC}) (y/n) " response
    [[ "$response" =~ ^[Yy]$ ]]
}

# Check if running on Linux
if [[ "$OSTYPE" != "linux-gnu"* ]]; then
    print_error "This script is designed for Linux (Raspberry Pi)"
    exit 1
fi

# Check for Python 3.11+
print_status "Checking Python version..."
if command -v python3 &> /dev/null; then
    PYTHON_VERSION=$(python3 --version | cut -d' ' -f2 | cut -d'.' -f1,2)
    REQUIRED_VERSION="3.11"
    
    if [ "$(printf '%s\n' "$REQUIRED_VERSION" "$PYTHON_VERSION" | sort -V | head -n1)" = "$REQUIRED_VERSION" ]; then
        print_success "Python $PYTHON_VERSION found"
    else
        print_error "Python 3.11+ required, found $PYTHON_VERSION"
        echo "Install with: sudo apt update && sudo apt install python3.11 python3.11-venv"
        exit 1
    fi
else
    print_error "Python 3 not found"
    echo "Install with: sudo apt update && sudo apt install python3.11 python3.11-venv"
    exit 1
fi

# Check for uv
print_status "Checking for uv package manager..."
if ! command -v uv &> /dev/null; then
    print_warning "uv not found, installing..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
    print_success "uv installed"
else
    print_success "uv found"
fi

# Check for Tailscale
print_status "Checking for Tailscale..."
if ! command -v tailscale &> /dev/null; then
    print_warning "Tailscale not found, installing..."
    curl -fsSL https://tailscale.com/install.sh | sh
    print_success "Tailscale installed"
    print_warning "Please run 'sudo tailscale up' to connect to your tailnet"
else
    print_success "Tailscale found"
    
    # Check if Tailscale is connected
    if tailscale status &> /dev/null; then
        print_success "Tailscale is connected"
    else
        print_warning "Tailscale is not connected"
        print_warning "Please run 'sudo tailscale up' to connect to your tailnet"
    fi
fi

# Create project directory if needed
print_status "Setting up project directory..."
if [ ! -d "$PROJECT_DIR" ]; then
    if [ -d "$(pwd)/src/wetransfer_clone" ]; then
        # We're already in the project directory
        PROJECT_DIR="$(pwd)"
        print_success "Using current directory: $PROJECT_DIR"
    else
        print_error "Please run this script from the project directory"
        exit 1
    fi
else
    print_success "Project directory: $PROJECT_DIR"
fi

cd "$PROJECT_DIR"

# Install dependencies
print_status "Installing Python dependencies..."
uv sync
print_success "Dependencies installed"

# Create data directory
print_status "Creating data directory..."
DATA_DIR="$HOME/.wetransfer-clone"

if [ -d "$DATA_DIR" ]; then
    echo -e "${YELLOW}Data directory already exists: $DATA_DIR${NC}"
    if confirm "Clean up existing files in the data directory?"; then
        print_warning "Removing existing data directory contents..."
        rm -rf "$DATA_DIR"/*
        print_success "Existing files cleaned up"
    else
        print_success "Keeping existing files"
    fi
fi

mkdir -p "$DATA_DIR"
chmod 755 "$DATA_DIR"
print_success "Data directory ready at $DATA_DIR"

# Create .env file from template
print_status "Creating configuration file..."
ENV_FILE="$DATA_DIR/.env"
ENV_TEMPLATE="$PROJECT_DIR/.env.example"

if [ ! -f "$ENV_TEMPLATE" ]; then
    print_warning "No .env.example found, skipping .env creation"
elif [ -f "$ENV_FILE" ]; then
    print_warning "Configuration file already exists at $ENV_FILE"
    if confirm "Update configuration file from template (.env.example)?"; then
        cp "$ENV_TEMPLATE" "$ENV_FILE"
        print_success "Configuration file updated from template"
        print_warning "Review $ENV_FILE to ensure your custom settings are preserved"
    else
        print_success "Keeping existing configuration file"
    fi
else
    cp "$ENV_TEMPLATE" "$ENV_FILE"
    print_success "Created configuration file at $ENV_FILE"
    print_warning "Edit $ENV_FILE to customize settings if needed"
fi

# Update service file with correct paths
print_status "Configuring systemd service..."
SERVICE_TEMPLATE="$PROJECT_DIR/wetransfer.service.template"
SERVICE_FILE="/etc/systemd/system/$SERVICE_NAME"

if [ ! -f "$SERVICE_TEMPLATE" ]; then
    print_error "Service template not found: $SERVICE_TEMPLATE"
    exit 1
fi

# Replace placeholders in service template
sed \
    -e "s|{{USER}}|$USER|g" \
    -e "s|{{HOME}}|$HOME|g" \
    -e "s|{{PROJECT_DIR}}|$PROJECT_DIR|g" \
    "$SERVICE_TEMPLATE" | sudo tee "$SERVICE_FILE" > /dev/null

print_success "Service file created at $SERVICE_FILE"

# Reload systemd
print_status "Reloading systemd..."
sudo systemctl daemon-reload
print_success "Systemd reloaded"

# Enable service
print_status "Enabling wetransfer service..."
if sudo systemctl is-enabled --quiet "$SERVICE_NAME" 2>/dev/null; then
    print_success "Service already enabled"
else
    sudo systemctl enable "$SERVICE_NAME"
    print_success "Service enabled (will start on boot)"
fi

# Start service
print_status "Starting wetransfer service..."
if sudo systemctl is-active --quiet "$SERVICE_NAME"; then
    print_success "Service is already running"
elif sudo systemctl start "$SERVICE_NAME"; then
    print_success "Service started"
else
    print_error "Failed to start service"
    echo "Check logs with: journalctl -u $SERVICE_NAME -n 50"
    exit 1
fi

# Wait a moment for service to start
sleep 2

# Check service status
print_status "Checking service status..."
if sudo systemctl is-active --quiet "$SERVICE_NAME"; then
    print_success "Service is running"
else
    print_error "Service is not running"
    echo "Check status with: sudo systemctl status $SERVICE_NAME"
    exit 1
fi

# Configure Tailscale Funnel
print_status "Configuring Tailscale Funnel..."
if tailscale status &> /dev/null; then
    # Note: Tailscale Funnel/Serve configuration will be done automatically when creating shares
    # This is because the CLI handles the configuration with proper error handling
    print_status "Tailscale Funnel will be configured automatically when creating shares"
    print_warning "Make sure to enable Serve on your tailnet at: https://login.tailscale.com/admin/acls"
    print_warning "Look for 'Tailscale Serve' in the admin console and enable it for your account"
else
    print_warning "Tailscale not connected, skipping funnel configuration"
    print_warning "Run 'sudo tailscale up' to connect"
fi

# Create shell aliases
print_status "Setting up shell aliases..."
SHELL_RC="$HOME/.bashrc"
if [ -f "$HOME/.zshrc" ]; then
    SHELL_RC="$HOME/.zshrc"
fi

if ! grep -q "alias share=" "$SHELL_RC" 2>/dev/null; then
    echo "" >> "$SHELL_RC"
    echo "# WeTransfer Clone aliases" >> "$SHELL_RC"
    echo "alias share='uv run --directory $PROJECT_DIR share'" >> "$SHELL_RC"
    echo "alias wetransfer-logs='tail -f $HOME/.wetransfer-clone/service.log'" >> "$SHELL_RC"
    echo "alias wetransfer-status='sudo systemctl status $SERVICE_NAME'" >> "$SHELL_RC"
    print_success "Shell aliases added to $SHELL_RC"
    print_warning "Run 'source $SHELL_RC' or restart your shell to use aliases"
else
    print_success "Shell aliases already configured"
fi

# Print summary
echo ""
echo -e "${GREEN}======================================${NC}"
echo -e "${GREEN}✓ Setup Complete!${NC}"
echo -e "${GREEN}======================================${NC}"
echo ""
echo -e "${BLUE}Service Status:${NC}"
echo "  • Service: $(sudo systemctl is-active $SERVICE_NAME)"
echo "  • Logs: $HOME/.wetransfer-clone/service.log"
echo ""
echo -e "${BLUE}Quick Commands:${NC}"
echo "  • Share a file: ${GREEN}uv run share create <file> -d 7 -n 10${NC}"
echo "  • List shares:  ${GREEN}uv run share list${NC}"
echo "  • Check status: ${GREEN}uv run share status${NC}"
echo ""
echo -e "${BLUE}Service Management:${NC}"
echo "  • View status:  ${GREEN}sudo systemctl status $SERVICE_NAME${NC}"
echo "  • View logs:    ${GREEN}journalctl -u $SERVICE_NAME -f${NC}"
echo "  • Restart:      ${GREEN}sudo systemctl restart $SERVICE_NAME${NC}"
echo "  • Stop:         ${GREEN}sudo systemctl stop $SERVICE_NAME${NC}"
echo ""
echo -e "${BLUE}Shell Aliases (after sourcing $SHELL_RC):${NC}"
echo "  • ${GREEN}share${NC} - Run share commands from anywhere"
echo "  • ${GREEN}wetransfer-logs${NC} - View service logs"
echo "  • ${GREEN}wetransfer-status${NC} - Check service status"
echo ""
echo -e "${BLUE}Tailscale Funnel Setup:${NC}"
echo "  • Your CLI will auto-configure Tailscale Serve/Funnel when creating shares"
echo "  • You must enable 'Tailscale Serve' in your account:"
echo "    ${GREEN}https://login.tailscale.com/admin/acls${NC}"
echo "  • After enabling, your shares will be publicly accessible"
echo ""

if ! tailscale status &> /dev/null; then
    echo -e "${YELLOW}Note: Tailscale is not connected${NC}"
    echo -e "Run: ${GREEN}sudo tailscale up${NC}"
    echo ""
fi

print_success "You're all set! Try creating your first share:"
echo -e "  ${GREEN}uv run share create <file>${NC}"
echo ""
echo -e "${YELLOW}To uninstall later, run: ./uninstall.sh${NC}"
