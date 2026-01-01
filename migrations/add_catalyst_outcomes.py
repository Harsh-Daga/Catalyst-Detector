"""
Database Migration: Add CatalystOutcome table
Run this to create the new catalyst_outcomes table for tracking
"""

import sys
import os

# Add src directory to path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src_path = os.path.join(project_root, 'src')
sys.path.insert(0, src_path)

from database.models import Base, db
from loguru import logger


def migrate():
    """Create the catalyst_outcomes table"""
    try:
        logger.info("Creating catalyst_outcomes table...")

        # Import the model to ensure it's registered
        from database.models import CatalystOutcome

        # Create all tables (will only create missing ones)
        Base.metadata.create_all(db.engine)

        logger.info("✅ Migration complete: catalyst_outcomes table created")
        return True

    except Exception as e:
        logger.error(f"❌ Migration failed: {e}")
        return False


if __name__ == "__main__":
    migrate()
