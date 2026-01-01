#!/bin/bash

# Catalyst Detector - Stop Script
# Gracefully stops the autonomous monitoring daemon

set -e

# Color codes
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Project paths
PROJECT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PID_FILE="$PROJECT_DIR/data/daemon.pid"

print_status() {
    echo -e "${GREEN}✓${NC} $1"
}

print_error() {
    echo -e "${RED}✗${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}⚠${NC} $1"
}

echo -e "${BLUE}Stopping Catalyst Detector...${NC}"
echo ""

# Check if PID file exists
if [ ! -f "$PID_FILE" ]; then
    print_error "Daemon is not running (PID file not found)"
    exit 1
fi

# Read PID
PID=$(cat "$PID_FILE")

# Check if process is actually running
if ! ps -p "$PID" > /dev/null 2>&1; then
    print_warning "Daemon process not found (stale PID file)"
    rm "$PID_FILE"
    exit 0
fi

# Send SIGTERM for graceful shutdown
echo "Sending shutdown signal to daemon (PID: $PID)..."
kill -TERM "$PID"

# Wait for process to stop (max 30 seconds)
WAIT_TIME=0
MAX_WAIT=30

while ps -p "$PID" > /dev/null 2>&1; do
    if [ $WAIT_TIME -ge $MAX_WAIT ]; then
        print_warning "Daemon did not stop gracefully, forcing shutdown..."
        kill -KILL "$PID"
        sleep 1
        break
    fi

    sleep 1
    WAIT_TIME=$((WAIT_TIME + 1))
    echo -n "."
done

echo ""

# Verify it stopped
if ps -p "$PID" > /dev/null 2>&1; then
    print_error "Failed to stop daemon"
    exit 1
else
    print_status "Daemon stopped successfully"
    rm -f "$PID_FILE"
fi

echo ""
echo -e "${GREEN}╔════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}║   ✓ CATALYST DETECTOR STOPPED             ║${NC}"
echo -e "${GREEN}╚════════════════════════════════════════════╝${NC}"
echo ""
echo "To start again, run: ./start.sh"
echo ""
