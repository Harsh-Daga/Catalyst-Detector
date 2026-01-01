#!/bin/bash
# Catalyst Detector - Start Script

set -e

GREEN='\033[0;32m'
RED='\033[0;31m'
BLUE='\033[0;34m'
NC='\033[0m'

PROJECT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PID_FILE="$PROJECT_DIR/data/daemon.pid"
LOG_FILE="$PROJECT_DIR/data/logs/daemon.log"

echo -e "${BLUE}╔════════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║   CATALYST DETECTOR - Start               ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════════╝${NC}"
echo ""

# Check if already running
if [ -f "$PID_FILE" ]; then
    PID=$(cat "$PID_FILE")
    if ps -p "$PID" > /dev/null 2>&1; then
        echo -e "${RED}✗${NC} Already running (PID: $PID)"
        echo "  Run ./stop.sh first"
        exit 1
    else
        rm "$PID_FILE"
    fi
fi

# Activate virtual environment if it exists
if [ -d "venv" ]; then
    source venv/bin/activate
    echo -e "${GREEN}✓${NC} Virtual environment activated"
else
    echo -e "${BLUE}ℹ${NC} No virtual environment (run setup first)"
fi

# Run system check
echo ""
python3 check_system.py
if [ $? -ne 0 ]; then
    echo ""
    echo "Fix the issues above, then run ./start.sh again"
    exit 1
fi

# Create log directory
mkdir -p "$(dirname "$LOG_FILE")"

# Start daemon
echo ""
echo "Starting daemon..."
nohup python3 -u src/daemon.py > "$LOG_FILE" 2>&1 &
DAEMON_PID=$!

# Save PID
echo "$DAEMON_PID" > "$PID_FILE"

# Wait and check
sleep 2
if ps -p "$DAEMON_PID" > /dev/null 2>&1; then
    echo -e "${GREEN}✓${NC} Daemon started (PID: $DAEMON_PID)"
    echo ""
    echo -e "${GREEN}╔════════════════════════════════════════════╗${NC}"
    echo -e "${GREEN}║   ✓ SYSTEM RUNNING                        ║${NC}"
    echo -e "${GREEN}╚════════════════════════════════════════════╝${NC}"
    echo ""
    echo "Commands:"
    echo "  ./status.sh  - Check status"
    echo "  ./stop.sh    - Stop daemon"
    echo "  tail -f $LOG_FILE  - View logs"
    echo ""
else
    echo -e "${RED}✗${NC} Failed to start"
    rm "$PID_FILE"
    echo "Check logs: tail -f $LOG_FILE"
    exit 1
fi
