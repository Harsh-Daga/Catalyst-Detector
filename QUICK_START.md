# ⚡ Quick Start Guide

Get Catalyst Detector running in 5 minutes!

## 🚀 Fastest Method (Makefile)

```bash
# 1. Clone
git clone https://github.com/yourusername/catalyst-detector.git
cd catalyst-detector

# 2. One-command setup
make init

# 3. Add API keys
nano .env
# Required: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, GROQ_API_KEY

# 4. Start monitoring
make daemon

# 5. Watch alerts roll in!
make logs
```

## 🐳 Docker Method

```bash
# 1. Clone
git clone https://github.com/yourusername/catalyst-detector.git
cd catalyst-detector

# 2. Configure
cp .env.example .env
nano .env  # Add your API keys

# 3. Start
docker-compose up -d

# 4. View logs
docker-compose logs -f
```

## 🔑 Getting API Keys (All FREE!)

### Required (5 minutes)

1. **Telegram Bot** (for alerts)
   - Open Telegram, message [@BotFather](https://t.me/botfather)
   - Send: `/newbot`
   - Follow prompts → Copy token to `TELEGRAM_BOT_TOKEN`
   - Message your new bot, get chat ID from [@userinfobot](https://t.me/userinfobot)
   - Copy to `TELEGRAM_CHAT_ID`

2. **Groq API** (for AI analysis)
   - Visit: https://console.groq.com/keys
   - Sign up (free)
   - Create API key → Copy to `GROQ_API_KEY`

### Optional (for enhanced features)

3. **Financial Modeling Prep** (250 free calls/day)
   - Visit: https://site.financialmodelingprep.com/developer/docs
   - Sign up → Copy to `FMP_API_KEY`

4. **StockTwits** (social sentiment)
   - Visit: https://api.stocktwits.com/developers/docs
   - Sign up → Copy to `STOCKTWITS_TOKEN`

5. **Alpha Vantage** (technical indicators)
   - Visit: https://www.alphavantage.co/support/#api-key
   - Get free key → Copy to `ALPHA_VANTAGE_KEY`

## 📱 Test Your Setup

```bash
# Activate environment
source venv/bin/activate

# Test Telegram
python -c "from utils.notifications import telegram_notifier; telegram_notifier.send_test_message()"

# You should receive a test message in Telegram!
```

## 🎯 What Happens Next?

1. Daemon scans SEC filings every 5 minutes
2. AI analyzes each filing for catalysts
3. High-scoring positive catalysts are enriched with:
   - Technical analysis (RSI, MACD, support/resistance)
   - Analyst ratings and price targets
   - Social sentiment (Reddit, StockTwits)
   - Institutional ownership
   - Sector momentum
4. Comprehensive alert sent to your Telegram

## 🔧 Common Issues

### "TA-Lib not found"
```bash
# macOS
brew install ta-lib

# Ubuntu/Debian
sudo apt-get install libta-lib-dev

# Windows
# Download from: https://github.com/cgohlke/talib-build/releases
```

### "Telegram bot not responding"
- Verify `TELEGRAM_BOT_TOKEN` is correct
- Make sure you've sent `/start` to your bot
- Check `TELEGRAM_CHAT_ID` matches your chat

### "No catalysts detected"
- Normal! Catalysts are sporadic
- Check logs: `make logs` or `tail -f data/logs/daemon.log`
- Try lowering threshold in `src/utils/intelligence.py` (line 32)

### "API rate limit exceeded"
- Free APIs have limits (see README)
- System automatically disables failed API calls
- Core functionality works without optional APIs

## 📊 Customization

### Adjust Alert Threshold
Edit `src/utils/intelligence.py`:
```python
self.alert_threshold = 60  # Lower = more alerts (50-80 range)
```

### Change Scan Frequency
Edit `.env`:
```bash
SCAN_INTERVAL=300  # Seconds between scans (default: 5 min)
```

### Filter Specific Sectors
Edit `src/utils/intelligence.py` → `should_alert()` method

## 🎓 Next Steps

- Read [ARCHITECTURE.md](ARCHITECTURE.md) to understand the system
- Check [CONTRIBUTING.md](CONTRIBUTING.md) to add features
- Review alerts and tune your threshold
- Set up outcome tracking to learn from history

## 💬 Get Help

- **Issues**: https://github.com/yourusername/catalyst-detector/issues
- **Discussions**: https://github.com/yourusername/catalyst-detector/discussions
- **Security**: See [SECURITY.md](SECURITY.md)

---

**Happy catalyst hunting! 🚀📈**
