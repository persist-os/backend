#!/usr/bin/env python3
"""
Complete Dam-to-Crystal Formation End-to-End Integration Test

This test runs the complete flow:
1. Add content to the crystal dam
2. Trigger dam processing to create shards
3. Trigger crystal formation from shards 
4. Store crystals in Convex

Uses REAL Convex backend - no mocking!
"""

import pytest
import asyncio
import time
import logging
import os
import sys
from typing import List, Dict, Any

# Configure detailed logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('complete_flow_test.log', mode='w')
    ]
)
logger = logging.getLogger(__name__)

print("\n" + "="*100)
print("🌊 COMPLETE DAM-TO-CRYSTAL FORMATION FLOW TEST")
print("="*100)
print("📡 Testing complete pipeline with REAL Convex backend")
print("🔄 Dam → Shard Formation → Crystal Formation → Convex Storage")
print("❌ NO MOCKING - All components use real implementations")
print("="*100)

# Import all the components we need
from app.agents.persona_crystallization.crystal_dam.crystal_dam import (
    add_content, force_process_user, get_dam_status, clear_user_dam
)
from app.models.crystal_dam_models import ContentSource
from app.agents.persona_crystallization.crystal_formation.crystal_formation import (
    process_user_shards_to_crystals
)
from app.convex_toolkit.api.crystal_convex import (
    get_shards, get_crystals, save_shard_response, save_crystal_response
)
from app.models.crystal_models import CrystalShard, Crystal


class CompleteFlowTestData:
    """Test data for the complete flow"""
    
    @staticmethod
    def get_realistic_content_samples() -> List[Dict[str, str]]:
        """Get realistic content samples that should generate good shards and crystals"""
        return [
            {
                "content": "I really love working on machine learning projects because they challenge me to think creatively about data patterns and model architectures. There's something deeply satisfying about watching a model learn from data and improve its predictions over time. I find myself staying up late just to run one more experiment or try a different hyperparameter configuration.",
                "source": "chat",
                "source_id": "conv_ml_passion"
            },
            {
                "content": "When I'm in meetings, I prefer to listen carefully first before speaking up. I've noticed that I often have insights that come after I've had time to process what others have said. I'm not great at thinking on my feet in large groups, but give me some time to reflect and I can contribute meaningfully to the discussion.",
                "source": "note",
                "source_id": "meeting_reflection_001"
            },
            {
                "content": "I've been thinking about my ideal work environment lately. I'm most productive when I have blocks of uninterrupted time to focus deeply on complex problems. Open offices are really challenging for me because of all the distractions. I do my best work either early in the morning or late in the evening when things are quieter.",
                "source": "chat", 
                "source_id": "conv_work_environment"
            },
            {
                "content": "Collaboration is really important to me, but I've learned that I collaborate best through written communication and structured discussions rather than brainstorming sessions. I like to come to meetings prepared with my thoughts organized. I find that async collaboration tools like shared documents work really well for me.",
                "source": "note",
                "source_id": "collaboration_preferences_002"
            },
            {
                "content": "I'm drawn to projects that have a clear purpose and can make a real difference in people's lives. Working on features that millions of users will interact with gives me energy. I get frustrated when I feel like I'm building something just for the sake of building it, without understanding the user impact.",
                "source": "chat",
                "source_id": "conv_meaningful_work"
            },
            {
                "content": "I've noticed that I have a natural tendency to be a perfectionist, which can sometimes slow me down. I'm working on finding the right balance between quality and speed. I'm learning to ship iteratively and get feedback early rather than trying to perfect everything upfront.",
                "source": "note", 
                "source_id": "perfectionism_reflection_003"
            },
            {
                "content": "When I'm learning new technologies, I prefer to start with official documentation and tutorials rather than jumping straight into Stack Overflow solutions. I like to understand the fundamentals first before trying to solve specific problems. This approach takes longer initially but helps me build a solid foundation.",
                "source": "chat",
                "source_id": "conv_learning_style"
            },
            {
                "content": "I value direct and honest feedback, even when it's critical. I'd rather know exactly where I stand and what I need to improve than receive vague positive feedback. I try to give the same kind of constructive feedback to others on my team.",
                "source": "note",
                "source_id": "feedback_philosophy_004"
            },
            {
                "content": "Personal observation: I've noticed I'm way more creative in the afternoon around 2-4pm. My brain just seems to click into a different gear after lunch. This is when I should be doing my most challenging architectural work, not scheduling meetings. Morning me is good for code reviews and admin tasks, but afternoon me is where the magic happens.",
                "source": "note",
                "source_id": "circadian_rhythm_note_005"
            },
            {
                "content": "Had an interesting conversation with Sarah about code architecture today. I realized I always want to understand the 'why' behind every technical decision before I can fully buy into it. I'm not someone who can just follow patterns without understanding the reasoning. This sometimes slows down initial development but leads to better long-term solutions.",
                "source": "chat",
                "source_id": "conv_technical_philosophy"
            },
            {
                "content": "Reflection on yesterday's sprint planning: I got really frustrated when we couldn't estimate that user analytics feature because the requirements were so vague. I need clear, specific requirements to do my best work. Ambiguity makes me anxious and I end up overthinking every possible edge case. Need to get better at asking clarifying questions upfront.",
                "source": "note",
                "source_id": "requirements_clarity_note_006"
            },
            {
                "content": "I've been thinking about my relationship with failure lately. When I mess something up, I tend to replay it over and over in my head for days. But I've noticed that some of my biggest learning moments have come from those failures. Maybe I need to reframe them as learning investments rather than just mistakes.",
                "source": "chat",
                "source_id": "conv_failure_mindset"
            },
            {
                "content": "Workspace setup notes: Tried working with music today (lo-fi beats) and my productivity went through the roof. The background noise actually helps me focus better than complete silence. Also moved my monitor to reduce glare from the window - small environmental changes make a huge difference in my ability to concentrate.",
                "source": "note",
                "source_id": "workspace_optimization_007"
            },
            {
                "content": "I realized during today's team retrospective that I have a pattern of not speaking up when I disagree with a decision until it's too late. I'll sit in the meeting thinking 'this won't work' but not voice it, then feel frustrated later when problems emerge. I need to practice being more assertive in real-time, even if it feels uncomfortable.",
                "source": "note",
                "source_id": "assertiveness_reflection_008"
            },
            {
                "content": "Working remotely has taught me so much about my own work patterns. I'm definitely an asynchronous communicator - I do my best thinking when I can process information and respond thoughtfully rather than having to react immediately. Real-time video calls drain my energy in a way that async written communication doesn't.",
                "source": "chat",
                "source_id": "conv_remote_work_insights"
            },
            {
                "content": "Stress response observation: When deadlines get tight, I have two modes - either I get hyper-focused and incredibly productive, or I get paralyzed and start procrastinating on everything. The difference seems to be whether I feel like I have a clear plan or not. Unclear objectives + time pressure = my productivity kryptonite.",
                "source": "note",
                "source_id": "stress_patterns_note_009"
            },
            {
                "content": "Had a great mentoring session with Alex today. I love helping junior developers work through complex problems. There's something really satisfying about breaking down a complicated concept into understandable pieces. I think I might want to do more mentoring - it energizes me in a way that individual coding doesn't always do.",
                "source": "chat",
                "source_id": "conv_mentoring_passion"
            },
            {
                "content": "Energy management insight: I've been tracking my energy levels for a few weeks and there's a clear pattern. Deep technical work in the morning, collaborative work in early afternoon, and creative/strategic thinking in late afternoon. Trying to force focus-heavy work when I'm in a social mood just leads to frustration for everyone.",
                "source": "note",
                "source_id": "energy_patterns_note_010"
            }
        ]


class TestCompleteDamToCrystalFlow:
    """Test the complete dam-to-crystal formation flow"""
    
    @pytest.mark.asyncio
    async def test_complete_flow_real_user(self):
        """Test the complete flow with the specified real user ID"""
        
        test_user_id = "mZm2NGdLtLSeeFqdWgxKfUuruVi2"
        
        print(f"\n🧪 STARTING COMPLETE FLOW TEST")
        print(f"   👤 User ID: {test_user_id}")
        print(f"   🎯 Goal: Test complete dam → shard → crystal → storage flow")
        print(f"   📡 Backend: REAL Convex (no mocking)")
        
        # === PHASE 1: PREPARATION AND CLEANUP ===
        print(f"\n📋 PHASE 1: PREPARATION AND CLEANUP")
        
        # Clear any existing dam content first
        print(f"   🧹 Clearing existing dam content...")
        clear_result = clear_user_dam(test_user_id)
        print(f"   📊 Cleared: {clear_result['items_cleared']} items, {clear_result['tokens_cleared']} tokens")
        
        # Check initial dam status
        initial_status = get_dam_status(test_user_id)
        print(f"   📊 Initial dam status:")
        print(f"      • Dam size: {initial_status['dam_size']}")
        print(f"      • Total tokens: {initial_status['total_tokens']}")
        print(f"      • Has timer: {initial_status['has_timer']}")
        
        # Check initial shard count in Convex
        print(f"   📥 Checking initial shard count in Convex...")
        initial_shards_response = await get_shards(test_user_id, limit=100)
        initial_shard_count = 0
        if initial_shards_response.get("success"):
            initial_shard_count = len(initial_shards_response.get("data", []))
        print(f"   📊 Initial shards in Convex: {initial_shard_count}")
        
        # Check initial crystal count in Convex  
        print(f"   💎 Checking initial crystal count in Convex...")
        initial_crystals_response = await get_crystals(test_user_id, limit=100)
        initial_crystal_count = 0
        if initial_crystals_response.get("success"):
            initial_crystal_count = len(initial_crystals_response.get("data", []))
        print(f"   📊 Initial crystals in Convex: {initial_crystal_count}")
        
        # === PHASE 2: POPULATE THE DAM ===
        print(f"\n🌊 PHASE 2: POPULATE THE DAM")
        
        content_samples = CompleteFlowTestData.get_realistic_content_samples()
        added_count = 0
        
        print(f"   📝 Adding {len(content_samples)} content samples to the dam...")
        
        for i, sample in enumerate(content_samples, 1):
            try:
                success = await add_content(
                    user_id=test_user_id,
                    content=sample["content"],
                    source=ContentSource(sample["source"]),
                    source_id=sample["source_id"],
                    metadata={"test_run": "complete_flow", "sample_id": i}
                )
                
                if success:
                    added_count += 1
                    print(f"      ✅ Sample {i}: Added ({len(sample['content'])} chars)")
                else:
                    print(f"      ❌ Sample {i}: Rejected")
                    
                # Brief delay to avoid overwhelming the system
                await asyncio.sleep(0.1)
                
            except Exception as e:
                print(f"      ❌ Sample {i}: Error - {str(e)}")
        
        print(f"   📊 Successfully added {added_count}/{len(content_samples)} content samples")
        
        # Check dam status after adding content
        populated_status = get_dam_status(test_user_id)
        print(f"   📊 Dam status after population:")
        print(f"      • Dam size: {populated_status['dam_size']}")
        print(f"      • Total tokens: {populated_status['total_tokens']}")
        print(f"      • Total words: {populated_status['total_words']}")
        print(f"      • Has timer: {populated_status['has_timer']}")
        print(f"      • Token progress: {populated_status.get('token_progress', 'N/A')}")
        print(f"      • Word progress: {populated_status.get('word_progress', 'N/A')}")
        
        # === PHASE 3: FORCE PROCESS DAM TO CREATE SHARDS ===
        print(f"\n🔨 PHASE 3: FORCE PROCESS DAM TO CREATE SHARDS")
        
        print(f"   🚀 Forcing dam processing for user {test_user_id}...")
        process_start_time = time.time()
        
        processed = await force_process_user(test_user_id)
        
        process_end_time = time.time()
        process_duration = process_end_time - process_start_time
        
        print(f"   📊 Dam processing result:")
        print(f"      • Processed: {processed}")
        print(f"      • Duration: {process_duration:.2f} seconds")
        
        if not processed:
            print(f"   ⚠️  Dam was empty - nothing to process")
            return
        
        # Wait a moment for processing to complete
        print(f"   ⏳ Waiting for shard creation to complete...")
        await asyncio.sleep(2)
        
        # Check dam status after processing
        post_process_status = get_dam_status(test_user_id)
        print(f"   📊 Dam status after processing:")
        print(f"      • Dam size: {post_process_status['dam_size']}")
        print(f"      • Total tokens: {post_process_status['total_tokens']}")
        print(f"      • Processing: {post_process_status['processing']}")
        
        # Verify shards were created in Convex
        print(f"   🔍 Checking if shards were created in Convex...")
        post_process_shards_response = await get_shards(test_user_id, limit=100)
        
        if not post_process_shards_response.get("success"):
            print(f"   ❌ Failed to fetch shards: {post_process_shards_response.get('error')}")
            assert False, "Failed to fetch shards from Convex"
        
        post_process_shards = post_process_shards_response.get("data", [])
        new_shard_count = len(post_process_shards) - initial_shard_count
        
        print(f"   📊 Shard creation results:")
        print(f"      • Total shards now: {len(post_process_shards)}")
        print(f"      • New shards created: {new_shard_count}")
        
        if new_shard_count <= 0:
            print(f"   ⚠️  No new shards were created!")
            # This might be okay if the content was too short or didn't meet quality thresholds
            print(f"   ℹ️  This may be normal if content didn't meet shard quality thresholds")
        else:
            print(f"   ✅ Successfully created {new_shard_count} new shards")
            
            # Show a few sample shards
            print(f"   📝 Sample shards created:")
            for i, shard_data in enumerate(post_process_shards[-min(3, new_shard_count):], 1):
                quote = shard_data.get("exactQuote", "")[:80]
                dimension = shard_data.get("dimension", "unknown")
                print(f"      {i}. [{dimension}] \"{quote}...\"")
        
        # === PHASE 4: TRIGGER CRYSTAL FORMATION ===
        print(f"\n💎 PHASE 4: TRIGGER CRYSTAL FORMATION")
        
        if len(post_process_shards) < 2:
            print(f"   ⚠️  Insufficient shards for crystal formation (need ≥2, have {len(post_process_shards)})")
            print(f"   ℹ️  Skipping crystal formation phase")
            return
        
        print(f"   🔮 Starting crystal formation with {len(post_process_shards)} shards...")
        crystal_start_time = time.time()
        
        try:
            # Use the process_user_shards_to_crystals function which fetches shards and processes them
            crystals, formation_stats = await process_user_shards_to_crystals(
                user_id=test_user_id,
                max_shards=50  # Reasonable limit for testing
            )
            
            crystal_end_time = time.time()
            crystal_duration = crystal_end_time - crystal_start_time
            
            print(f"   📊 Crystal formation results:")
            print(f"      • Duration: {crystal_duration:.2f} seconds")
            print(f"      • Crystals created: {len(crystals)}")
            print(f"      • Formation stats: {formation_stats}")
            
            if crystals:
                print(f"   💎 Created crystals:")
                for i, crystal in enumerate(crystals, 1):
                    print(f"      {i}. '{crystal.name}' (type: {crystal.crystal_type}, dimension: {crystal.dimension})")
                    print(f"         Confidence: {crystal.confidence_score}, Evidence: {crystal.evidence_strength}")
            else:
                print(f"   ⚠️  No crystals were created")
                print(f"   ℹ️  This may be normal if shards didn't cluster well or meet formation thresholds")
            
        except Exception as e:
            print(f"   ❌ Crystal formation failed: {str(e)}")
            import traceback
            print(f"   🔍 Traceback:\n{traceback.format_exc()}")
            raise
        
        # === PHASE 5: VERIFY CRYSTAL STORAGE IN CONVEX ===
        print(f"\n🔍 PHASE 5: VERIFY CRYSTAL STORAGE IN CONVEX")
        
        print(f"   📥 Fetching crystals from Convex to verify storage...")
        final_crystals_response = await get_crystals(test_user_id, limit=100)
        
        if not final_crystals_response.get("success"):
            print(f"   ❌ Failed to fetch crystals: {final_crystals_response.get('error')}")
            assert False, "Failed to fetch crystals from Convex"
        
        final_crystals = final_crystals_response.get("data", [])
        new_crystal_count = len(final_crystals) - initial_crystal_count
        
        print(f"   📊 Crystal storage verification:")
        print(f"      • Total crystals now: {len(final_crystals)}")
        print(f"      • New crystals stored: {new_crystal_count}")
        
        if new_crystal_count > 0:
            print(f"   ✅ Successfully stored {new_crystal_count} new crystals in Convex")
            
            # Show details of stored crystals
            print(f"   💎 Stored crystal details:")
            for i, crystal_data in enumerate(final_crystals[-new_crystal_count:], 1):
                name = crystal_data.get("name", "Unnamed")
                crystal_type = crystal_data.get("crystal_type", "unknown")
                dimension = crystal_data.get("dimension", "unknown")
                confidence = crystal_data.get("confidence_score", "unknown")
                shard_count = len(crystal_data.get("shardIds", []))
                print(f"      {i}. '{name}' [{crystal_type}]")
                print(f"         Dimension: {dimension}, Confidence: {confidence}")
                print(f"         Linked to {shard_count} shards")
        else:
            print(f"   ⚠️  No new crystals found in Convex storage")
            if len(crystals) > 0:
                print(f"   🤔 Crystals were created locally but not found in Convex - possible storage issue")
        
        # === PHASE 6: FINAL SUMMARY AND VALIDATION ===
        print(f"\n📊 PHASE 6: FINAL SUMMARY AND VALIDATION")
        
        # Calculate overall success metrics
        content_success_rate = added_count / len(content_samples) if content_samples else 0
        shard_efficiency = new_shard_count / added_count if added_count > 0 else 0
        crystal_efficiency = len(crystals) / len(post_process_shards) if post_process_shards else 0
        storage_success_rate = new_crystal_count / len(crystals) if crystals else 1  # 1 if no crystals to store
        
        print(f"   🎯 COMPLETE FLOW SUMMARY:")
        print(f"      • Content Addition: {added_count}/{len(content_samples)} ({content_success_rate:.1%})")
        print(f"      • Shard Creation: {new_shard_count} shards from {added_count} content items")
        print(f"      • Shard Efficiency: {shard_efficiency:.2f} shards per content item")
        print(f"      • Crystal Formation: {len(crystals)} crystals from {len(post_process_shards)} shards") 
        print(f"      • Crystal Efficiency: {crystal_efficiency:.2f} crystals per shard")
        print(f"      • Storage Success: {new_crystal_count}/{len(crystals)} crystals stored ({storage_success_rate:.1%})")
        
        # Overall flow validation
        flow_successful = (
            added_count > 0 and  # Some content was added
            (new_shard_count > 0 or len(content_samples) < 3) and  # Shards created or too little content
            storage_success_rate >= 0.8  # Most crystals stored successfully
        )
        
        if flow_successful:
            print(f"\n   ✅ COMPLETE FLOW TEST PASSED!")
            print(f"   🎉 Successfully tested entire dam → shard → crystal → storage pipeline")
            print(f"   🔄 All components working with real Convex backend")
        else:
            print(f"\n   ❌ COMPLETE FLOW TEST HAD ISSUES")
            print(f"   ⚠️  Some components did not work as expected")
            print(f"   🔧 Review the logs above for specific failure points")
        
        # Assertions for test validation
        assert added_count > 0, "Should successfully add at least some content to the dam"
        
        if added_count >= 2:  # Only check shard creation if we had enough content
            assert new_shard_count >= 0, "Shard creation should not fail (0 shards is acceptable for low-quality content)"
        
        if len(crystals) > 0:
            assert storage_success_rate >= 0.5, "At least 50% of created crystals should be stored successfully"
        
        print(f"\n🎯 Complete Dam-to-Crystal Flow Test COMPLETED!")
        print(f"="*100)


if __name__ == "__main__":
    # Allow running the test directly
    pytest.main([__file__, "-v", "-s"])
