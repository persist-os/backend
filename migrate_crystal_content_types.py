#!/usr/bin/env python3
"""
Migration script to update all existing "crystal" content types to "cognitive_field"
for backwards compatibility after schema changes.
"""

import asyncio
import logging
from app.convex_toolkit.api.vector_search_convex import migrate_crystal_content_types

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def main():
    """Run the crystal content type migration"""
    logger.info("Starting crystal content type migration...")

    try:
        result = await migrate_crystal_content_types()

        if result.success:
            data = result.data
            logger.info(f"✅ Migration completed successfully!")
            logger.info(f"   - Found: {data.get('totalFound', 0)} crystal embeddings")
            logger.info(f"   - Migrated: {data.get('migratedCount', 0)} to cognitive_field")
        else:
            logger.error(f"❌ Migration failed: {result.error}")
            return 1

    except Exception as e:
        logger.error(f"❌ Migration script failed: {e}", exc_info=True)
        return 1

    return 0

if __name__ == "__main__":
    exit_code = asyncio.run(main())
    exit(exit_code)
