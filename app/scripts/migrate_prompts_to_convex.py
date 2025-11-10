"""
Universal Prompt System - Static File Migration Script

Migrates all .txt prompt files from backend/app/prompts/ to Convex prompt blocks.

Following CONVEX_SAVE_ABSOLUTE_LAW:
- No system-managed fields in create calls
- Uses ConvexResponse pattern
- Proper error handling
"""

import os
import asyncio
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field, ConfigDict

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Import Convex toolkit (assumes proper setup)
import sys
backend_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(backend_root))

from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.convex_toolkit.models.base import ConvexResponse


class PromptBlockCreate(BaseModel):
    """
    Creation model for prompt blocks.
    Following CONVEX_SAVE_ABSOLUTE_LAW LAW #3: NO system-managed fields
    """
    content: str = Field(alias="content")
    type: str = Field(alias="type")  # "block" | "fragment" | "complete" | "learned"
    tags: List[str] = Field(alias="tags")
    scope: str = Field(alias="scope")  # "platform" | "project" | "widget" | "operation" | "user"
    scope_id: Optional[str] = Field(default=None, alias="scopeId")
    version: str = Field(alias="version")
    created_by: str = Field(alias="createdBy")
    description: Optional[str] = Field(default=None, alias="description")
    parent_id: Optional[str] = Field(default=None, alias="parentId")
    # NO effectiveness, usageCount, successRate - handler initializes these
    
    model_config = ConfigDict(
        populate_by_name=True,  # CRITICAL per LAW #4
        use_enum_values=True,
        extra="allow"
    )


class PromptFileMigrator:
    """Migrates prompt files to Convex prompt blocks."""
    
    def __init__(self, prompts_dir: str):
        self.prompts_dir = Path(prompts_dir)
        self.migrated_count = 0
        self.failed_count = 0
        self.skipped_count = 0
        
    def _determine_prompt_type(self, filename: str) -> str:
        """Determine prompt type based on filename."""
        if filename == "system.txt":
            return "block"  # System prompts are reusable blocks
        elif filename == "instructions.txt":
            return "block"  # Instructions are reusable blocks
        elif filename == "description.txt":
            return "fragment"  # Descriptions are partial pieces
        elif "suggestions" in filename:
            return "fragment"  # Suggestions are fragments
        elif "examples" in filename:
            return "fragment"  # Examples are fragments
        else:
            return "complete"  # Everything else is complete
            
    def _determine_scope(self, directory_path: str) -> tuple[str, Optional[str]]:
        """
        Determine scope and scopeId from directory structure.
        
        Returns: (scope, scopeId)
        """
        parts = directory_path.split(os.sep)
        
        # Platform-level prompts (affect all widgets)
        if "chat" in parts:
            return ("platform", None)
            
        # Widget-level prompts
        if any(w in parts for w in [
            "widget_artifact_executor",
            "widget_default",
            "project_widgets",
            "project_artifacts",
            "plan_generator",
        ]):
            widget_name = next((p for p in parts if "widget" in p or "project" in p or "plan" in p), None)
            return ("widget", widget_name)
            
        # Operation-level prompts (specific operations)
        if "artifacts" in parts:
            return ("operation", "artifact-generation")
            
        # Feature-level (treat as widget)
        return ("widget", parts[-1] if parts else "unknown")
    
    def _generate_tags(self, directory: str, filename: str, content: str) -> List[str]:
        """Generate tags based on directory, filename, and content analysis."""
        tags = []
        
        # Base tag from directory
        dir_name = os.path.basename(directory)
        if dir_name:
            tags.append(dir_name)
        
        # File type tag
        if filename == "system.txt":
            tags.append("system")
        elif filename == "instructions.txt":
            tags.append("instructions")
        elif filename == "description.txt":
            tags.append("description")
            
        # Content-based tags (simple keyword detection)
        content_lower = content.lower()
        
        if "artifact" in content_lower:
            tags.append("artifacts")
        if "widget" in content_lower or "family" in content_lower:
            tags.append("widgets")
        if "project" in content_lower:
            tags.append("project")
        if "identity" in content_lower or "you are" in content_lower:
            tags.append("identity")
        if "background" in content_lower or "async" in content_lower:
            tags.append("background-execution")
        if "quality" in content_lower or "thorough" in content_lower:
            tags.append("quality-focused")
            
        # Remove duplicates
        return list(set(tags))
    
    def _parse_prompt_file(self, file_path: Path) -> Optional[PromptBlockCreate]:
        """Parse a single prompt file into a PromptBlockCreate model."""
        try:
            # Read content
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                
            if not content:
                logger.warning(f"Skipping empty file: {file_path}")
                return None
                
            # Determine metadata
            relative_path = file_path.relative_to(self.prompts_dir)
            directory = str(relative_path.parent)
            filename = relative_path.name
            
            prompt_type = self._determine_prompt_type(filename)
            scope, scope_id = self._determine_scope(directory)
            tags = self._generate_tags(directory, filename, content)
            
            # Create description from filename and path
            description = f"Migrated from {directory}/{filename}"
            
            # Create model (NO system-managed fields per LAW #3)
            return PromptBlockCreate(
                content=content,
                type=prompt_type,
                tags=tags,
                scope=scope,
                scope_id=scope_id,
                version="1.0.0",  # Initial migration version
                created_by="migration_script",
                description=description
            )
            
        except Exception as e:
            logger.error(f"Failed to parse {file_path}: {e}", exc_info=True)
            return None
    
    async def _create_prompt_block(self, prompt: PromptBlockCreate) -> ConvexResponse:
        """
        Create a single prompt block in Convex.
        Following CONVEX_SAVE_ABSOLUTE_LAW patterns.
        """
        try:
            # Serialize to camelCase JSON (LAW #4: use by_alias=True)
            args = prompt.model_dump(by_alias=True, exclude_none=True)
            
            # Call Convex API
            response = await call_convex_api(
                path="api/prompts/create",
                method="POST",
                args=args
            )
            
            # Unwrap response (LAW #1: returns ConvexResponse)
            return unwrap_convex_response(response, context="create_prompt_block")
            
        except Exception as e:
            logger.error(f"Failed to create prompt block: {e}", exc_info=True)
            # LAW #1: Return ConvexResponse on exception
            return ConvexResponse(success=False, error=f"Failed to create: {str(e)}")
    
    async def _batch_create_prompts(self, prompts: List[PromptBlockCreate]) -> ConvexResponse:
        """
        Use batchCreatePromptBlocks mutation for efficient migration.
        """
        try:
            # Serialize all prompts
            prompts_data = [
                p.model_dump(by_alias=True, exclude_none=True)
                for p in prompts
            ]
            
            # Call batch endpoint
            response = await call_convex_api(
                path="api/prompts/batchCreate",
                method="POST",
                args={"prompts": prompts_data}
            )
            
            return unwrap_convex_response(response, context="batch_create_prompts")
            
        except Exception as e:
            logger.error(f"Batch create failed: {e}", exc_info=True)
            return ConvexResponse(success=False, error=f"Batch create failed: {str(e)}")
    
    async def migrate_all(self, batch_size: int = 10, dry_run: bool = False):
        """
        Migrate all prompt files to Convex.
        
        Args:
            batch_size: Number of prompts to batch together
            dry_run: If True, only parse files without creating in Convex
        """
        logger.info(f"🚀 Starting prompt migration from {self.prompts_dir}")
        logger.info(f"   Batch size: {batch_size}, Dry run: {dry_run}")
        
        # Find all .txt files
        txt_files = list(self.prompts_dir.rglob("*.txt"))
        logger.info(f"📄 Found {len(txt_files)} .txt files")
        
        # Skip prompt_parser.py (not a prompt file)
        txt_files = [f for f in txt_files if f.name != "prompt_parser.py"]
        
        # Parse all files
        prompts: List[PromptBlockCreate] = []
        for file_path in txt_files:
            prompt = self._parse_prompt_file(file_path)
            if prompt:
                prompts.append(prompt)
            else:
                self.skipped_count += 1
                
        logger.info(f"✅ Parsed {len(prompts)} prompts, skipped {self.skipped_count}")
        
        if dry_run:
            logger.info("🔍 DRY RUN MODE - Showing sample prompts:")
            for i, p in enumerate(prompts[:3]):
                logger.info(f"\n--- Prompt {i+1} ---")
                logger.info(f"Type: {p.type}")
                logger.info(f"Scope: {p.scope} (ID: {p.scope_id})")
                logger.info(f"Tags: {', '.join(p.tags)}")
                logger.info(f"Description: {p.description}")
                logger.info(f"Content length: {len(p.content)} chars")
            logger.info(f"\n✅ DRY RUN COMPLETE - {len(prompts)} prompts ready to migrate")
            return
        
        # Migrate in batches
        logger.info(f"💾 Migrating {len(prompts)} prompts in batches of {batch_size}...")
        
        for i in range(0, len(prompts), batch_size):
            batch = prompts[i:i+batch_size]
            logger.info(f"   Batch {i//batch_size + 1}: {len(batch)} prompts")
            
            # Use batch create for efficiency
            response = await self._batch_create_prompts(batch)
            
            # LAW #2: Use attributes, not .get()
            if response.success:
                self.migrated_count += len(batch)
                logger.info(f"   ✅ Batch successful: {response.data}")
            else:
                self.failed_count += len(batch)
                logger.error(f"   ❌ Batch failed: {response.error}")
        
        # Summary
        logger.info(f"\n{'='*60}")
        logger.info(f"🎉 MIGRATION COMPLETE")
        logger.info(f"   ✅ Migrated: {self.migrated_count}")
        logger.info(f"   ❌ Failed: {self.failed_count}")
        logger.info(f"   ⏭️  Skipped: {self.skipped_count}")
        logger.info(f"{'='*60}\n")


async def main():
    """Main migration entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Migrate prompt files to Convex")
    parser.add_argument(
        "--prompts-dir",
        default="/Users/ariahan/Documents/persistos/backend/app/prompts",
        help="Directory containing prompt files"
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=10,
        help="Number of prompts per batch"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse files only, don't create in Convex"
    )
    
    args = parser.parse_args()
    
    migrator = PromptFileMigrator(args.prompts_dir)
    await migrator.migrate_all(
        batch_size=args.batch_size,
        dry_run=args.dry_run
    )


if __name__ == "__main__":
    asyncio.run(main())

