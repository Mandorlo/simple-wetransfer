#!/bin/bash

# WeTransfer Clone Uninstall Script for Raspberry Pi
# This script removes the WeTransfer Clone service and cleans up configuration

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
SERVICE_NAME="wetransfer.service"
SERVICE_FILE="/etc/systemd/system/$SERVICE_NAME"
DATA_DIR="$HOME/.wetransfer-clone"
PROJECT_DIR="$HOME/wetransfer-clone"

echo -e "${RED}======================================${NC}"
echo -e "${RED}WeTransfer Clone Uninstall Script${NC}"
echo -e "${RED}======================================${NC}\n"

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

# Function to ask for confirmation
confirm() {
    local message="$1"
    local default="${2:-n}"
    local response

    if [ "$default" = "y" ]; then
        echo -n "$message [Y/n]: "
    else
        echo -n "$message [y/N]: "
    fi

    read response
    response=${response,,} # to lower case

    if [ "$default" = "y" ] && [ -z "$response" ]; then
        return 0
    elif [ "$response" = "y" ] || [ "$response" = "yes" ]; then
        return 0
    else
        return 1
    fi
}

# Check if running on Linux
if [[ "$OSTYPE" != "linux-gnu"* ]]; then
    print_error "This script is designed for Linux (Raspberry Pi)"
    exit 1
fi

echo -e "${YELLOW}This will remove the WeTransfer Clone service and data.${NC}"
echo -e "${YELLOW}Your shared files will be permanently deleted!${NC}\n"

if ! confirm "Are you sure you want to continue?"; then
    echo "Uninstall cancelled."
    exit 0
fi

# Stop and disable service
print_status "Stopping and disabling service..."
if sudo systemctl is-active --quiet "$SERVICE_NAME" 2>/dev/null; then
    sudo systemctl stop "$SERVICE_NAME"
    print_success "Service stopped"
else
    print_success "Service was not running"
fi

if sudo systemctl is-enabled --quiet "$SERVICE_NAME" 2>/dev/null; then
    sudo systemctl disable "$SERVICE_NAME"
    print_success "Service disabled"
else
    print_success "Service was not enabled"
fi

# Remove service file
print_status "Removing systemd service file..."
if [ -f "$SERVICE_FILE" ]; then
    sudo rm "$SERVICE_FILE"
    print_success "Service file removed"
else
    print_success "Service file was not found"
fi

# Reload systemd
print_status "Reloading systemd..."
sudo systemctl daemon-reload
print_success "Systemd reloaded"

# Remove data directory
print_status "Checking data directory..."
if [ -d "$DATA_DIR" ]; then
    echo -e "${YELLOW}Data directory found: $DATA_DIR${NC}"
    echo -e "${YELLOW}This contains all your shared files and logs!${NC}"
    if confirm "Remove the data directory and all shared files?"; then
        rm -rf "$DATA_DIR"
        print_success "Data directory removed: $DATA_DIR"
    else
        print_success "Data directory kept"
    fi
else
    print_success "Data directory was not found"
fi

# Remove project directory (optional)
if [ -d "$PROJECT_DIR" ]; then
    echo ""
    print_warning "Project directory found: $PROJECT_DIR"
    if confirm "Remove the project directory as well?"; then
        rm -rf "$PROJECT_DIR"
        print_success "Project directory removed"
    else
        print_success "Project directory kept"
    fi
fi

# Remove shell aliases
print_status "Removing shell aliases..."
SHELL_RC="$HOME/.bashrc"
if [ -f "$HOME/.zshrc" ]; then
    SHELL_RC="$HOME/.zshrc"
fi

if [ -f "$SHELL_RC" ]; then
    # Create backup of shell rc file
    cp "$SHELL_RC" "${SHELL_RC}.backup.$(date +%Y%m%d_%H%M%S)"

    # Remove WeTransfer Clone aliases
    sed -i '/# WeTransfer Clone aliases/,+3d' "$SHELL_RC"

    # Clean up any empty lines at the end
    sed -i -e :a -e '/^\s*$/d;N;ba' "$SHELL_RC"

    print_success "Shell aliases removed from $SHELL_RC"
    print_success "Backup created: ${SHELL_RC}.backup.*"
else
    print_success "Shell configuration file not found"
fi

# Check for remaining processes
print_status "Checking for remaining processes..."
if pgrep -f "wetransfer-service" > /dev/null; then
    print_warning "Some WeTransfer processes may still be running"
    if confirm "Kill remaining WeTransfer processes?"; then
        pkill -f "wetransfer-service"
        print_success "Processes killed"
    fi
else
    print_success "No remaining processes found"
fi

# Final status
echo ""
echo -e "${GREEN}======================================${NC}"
echo -e "${GREEN}✓ Uninstall Complete!${NC}"
echo -e "${GREEN}======================================${NC}"
echo ""
echo -e "${BLUE}What was removed:${NC}"
echo "  • Systemd service: $SERVICE_NAME"
echo "  • Service file: $SERVICE_FILE"
echo "  • Data directory: $DATA_DIR"
if [ ! -d "$PROJECT_DIR" ]; then
    echo "  • Project directory: $PROJECT_DIR"
fi
echo "  • Shell aliases from $SHELL_RC"
echo ""
echo -e "${YELLOW}Note: uv and Tailscale were left installed${NC}"
echo -e "${YELLOW}      (remove manually if no longer needed)${NC}"
echo ""
print_success "WeTransfer Clone has been completely removed"
