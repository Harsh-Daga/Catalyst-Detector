# Data Directory

This directory stores runtime data for the Catalyst Detector.

## Structure

```
data/
├── cache/          # Cached API responses and temporary data
├── logs/           # Application logs
├── processed/      # Processed data files
├── raw/            # Raw data files
└── preferences/    # User preferences
```

## Important

**All contents of this directory are git-ignored** for the following reasons:

1. **Database files** (`*.db`) - Contains user-specific runtime data
2. **Logs** (`*.log`) - Runtime logs with potentially sensitive info
3. **Cache** - Temporary data that can be regenerated
4. **PID files** - Process IDs for running daemons

## What Gets Created

When you run the application:

- `catalyst_detector.db` - SQLite database (40MB+)
- `daemon.pid` - Process ID file
- `logs/*.log` - Application logs (can grow to several MB)
- `cache/*` - Cached API responses

## Fresh Installation

On a fresh clone, this directory structure is preserved via `.gitkeep` files, but will be empty. The application will create necessary files on first run.

## Cleanup

To clean all data:

```bash
# Stop daemon first
make stop

# Clean data (keeps directory structure)
rm -f data/*.db data/*.pid
rm -rf data/logs/* data/cache/* data/processed/* data/raw/*
```

## Backup

To backup your data before reinstalling:

```bash
# Backup database
cp data/catalyst_detector.db data/catalyst_detector.db.backup

# Or backup entire data folder
tar -czf data_backup_$(date +%Y%m%d).tar.gz data/
```
