#!/bin/bash

# Catalyst Detector - Status Script
# Shows the current status of the autonomous monitoring daemon

set -e

# Color codes
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

# Project paths
PROJECT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PID_FILE="$PROJECT_DIR/data/daemon.pid"
LOG_FILE="$PROJECT_DIR/data/logs/daemon.log"
DB_FILE="$PROJECT_DIR/data/catalyst_detector.db"

print_status() {
    echo -e "${GREEN}✓${NC} $1"
}

print_error() {
    echo -e "${RED}✗${NC} $1"
}

print_info() {
    echo -e "${CYAN}ℹ${NC} $1"
}

echo -e "${BLUE}╔════════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║   CATALYST DETECTOR - System Status       ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════════╝${NC}"
echo ""

# Check daemon status
echo -e "${CYAN}Daemon Status:${NC}"
if [ -f "$PID_FILE" ]; then
    PID=$(cat "$PID_FILE")

    if ps -p "$PID" > /dev/null 2>&1; then
        print_status "Running (PID: $PID)"

        # Get process info
        UPTIME=$(ps -p "$PID" -o etime= | xargs)
        CPU=$(ps -p "$PID" -o %cpu= | xargs)
        MEM=$(ps -p "$PID" -o %mem= | xargs)
        RSS=$(ps -p "$PID" -o rss= | xargs)
        RSS_MB=$((RSS / 1024))

        echo "  • Uptime: $UPTIME"
        echo "  • CPU: ${CPU}%"
        echo "  • Memory: ${MEM}% (${RSS_MB} MB)"
    else
        print_error "Not running (stale PID file)"
        echo "  Run ./start.sh to start"
    fi
else
    print_error "Not running"
    echo "  Run ./start.sh to start"
fi

echo ""

# Check database
echo -e "${CYAN}Database:${NC}"
if [ -f "$DB_FILE" ]; then
    print_status "Database exists"

    # Get database stats using sqlite3
    if command -v sqlite3 &> /dev/null; then
        COMPANIES=$(sqlite3 "$DB_FILE" "SELECT COUNT(*) FROM companies;" 2>/dev/null || echo "N/A")
        FILINGS=$(sqlite3 "$DB_FILE" "SELECT COUNT(*) FROM filings;" 2>/dev/null || echo "N/A")
        CATALYSTS=$(sqlite3 "$DB_FILE" "SELECT COUNT(*) FROM catalysts;" 2>/dev/null || echo "N/A")
        ALERTS=$(sqlite3 "$DB_FILE" "SELECT COUNT(*) FROM alerts;" 2>/dev/null || echo "N/A")

        echo "  • Companies: $COMPANIES"
        echo "  • Filings: $FILINGS"
        echo "  • Catalysts: $CATALYSTS"
        echo "  • Alerts Sent: $ALERTS"
    else
        echo "  • Install sqlite3 for detailed stats"
    fi
else
    print_error "Database not initialized"
    echo "  Run ./start.sh to initialize"
fi

echo ""

# Check log file
echo -e "${CYAN}Recent Activity:${NC}"
if [ -f "$LOG_FILE" ]; then
    print_status "Log file exists"

    # Show last 5 log lines
    echo ""
    echo "Last 5 log entries:"
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    tail -n 5 "$LOG_FILE" | sed 's/^/  /'
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
else
    print_error "No log file found"
fi

echo ""

# Check environment
echo -e "${CYAN}Configuration:${NC}"
if [ -f "$PROJECT_DIR/.env" ]; then
    print_status ".env file configured"

    # Check required variables (without exposing values)
    source "$PROJECT_DIR/.env"

    if [ -n "$TELEGRAM_BOT_TOKEN" ]; then
        print_status "Telegram bot token configured"
    else
        print_error "Telegram bot token missing"
    fi

    if [ -n "$TELEGRAM_CHAT_ID" ]; then
        print_status "Telegram chat ID configured"
    else
        print_error "Telegram chat ID missing"
    fi

    if [ -n "$GROQ_API_KEY" ]; then
        print_status "Groq API key configured"
    else
        print_info "Groq API key not configured (optional)"
    fi
else
    print_error ".env file not found"
fi

echo ""

# Check Ollama
echo -e "${CYAN}AI/ML Services:${NC}"
if command -v ollama &> /dev/null; then
    print_status "Ollama installed"

    # Check if llama3.1:8b is available
    if ollama list 2>/dev/null | grep -q "llama3.1:8b"; then
        print_status "llama3.1:8b model available"
    else
        print_info "llama3.1:8b model not found"
        echo "  Install with: ollama pull llama3.1:8b"
    fi
else
    print_info "Ollama not installed (optional)"
fi

echo ""

# Useful commands
echo -e "${CYAN}Useful Commands:${NC}"
echo "  • Start daemon:    ./start.sh"
echo "  • Stop daemon:     ./stop.sh"
echo "  • View logs:       tail -f data/logs/daemon.log"
echo "  • Check status:    ./status.sh"
echo ""
