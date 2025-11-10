"""
Lua Script Manager for Atomic Redis Operations

Provides preloaded Lua scripts that execute atomically on Redis server,
reducing network round-trips from 3 to 1 per operation.

Performance Impact: 66% latency reduction per operation
Source: Claude Report Section 8 (lines 404-474)
"""

import json
import logging
from typing import Dict, Any, Optional
import redis.asyncio as redis
from redis.exceptions import NoScriptError

logger = logging.getLogger(__name__)


class LuaScriptManager:
    """
    Preloaded Lua scripts for atomic Redis operations.
    
    Benefits:
    - 1 round-trip instead of 3 (xreadgroup + mark processing + status update)
    - Atomic execution (no race conditions)
    - Server-side logic (reduce network overhead)
    """
    
    # Atomic claim script: xreadgroup + mark processing in 1 call
    ATOMIC_CLAIM_SCRIPT = """
        local stream = KEYS[1]
        local group = KEYS[2]
        local consumer = KEYS[3]
        local block_ms = ARGV[1]
        
        -- Try non-blocking read first (instant if jobs available)
        local messages = redis.call('XREADGROUP', 'GROUP', group, consumer,
                                   'COUNT', '1', 'BLOCK', '0', 'STREAMS', stream, '>')
        
        if #messages == 0 then
            -- No immediate jobs, try blocking read
            messages = redis.call('XREADGROUP', 'GROUP', group, consumer,
                                 'COUNT', '1', 'BLOCK', block_ms, 'STREAMS', stream, '>')
        end
        
        if #messages == 0 then
            return nil
        end
        
        -- Extract job and mark as processing atomically
        if #messages > 0 and #messages[1][2] > 0 then
            local msg_id = messages[1][2][1][1]
            local timestamp = redis.call('TIME')[1]
            
            -- Mark processing with 5-minute TTL (prevents stuck jobs)
            redis.call('SETEX', 'processing:' .. msg_id, 300, timestamp)
            
            return messages
        end
        
        return nil
    """
    
    # Atomic enqueue script: xadd + memory-based trim in 1 call
    ATOMIC_ENQUEUE_SCRIPT = """
        local stream = KEYS[1]
        local max_memory_bytes = tonumber(ARGV[1])
        local job_type = ARGV[2]
        local user_id = ARGV[3]
        local payload = ARGV[4]
        local priority = ARGV[5]
        local enqueued_at = ARGV[6]
        local job_id = ARGV[7]
        local process_after = ARGV[8]
        
        -- Build job data
        local job_fields = {
            'type', job_type,
            'user_id', user_id,
            'payload', payload,
            'priority', priority,
            'enqueued_at', enqueued_at
        }
        
        if job_id ~= '' then
            table.insert(job_fields, 'job_id')
            table.insert(job_fields, job_id)
        end
        
        if process_after ~= '' then
            table.insert(job_fields, 'process_after')
            table.insert(job_fields, process_after)
        end
        
        -- Add job to stream (approximate MAXLEN for efficiency)
        local msg_id = redis.call('XADD', stream, 'MAXLEN', '~', '10000', '*', unpack(job_fields))
        
        -- Memory-based trimming (Phase 3 enhancement)
        local mem_usage = redis.call('MEMORY', 'USAGE', stream)
        if mem_usage and tonumber(mem_usage) > max_memory_bytes then
            local stream_len = redis.call('XLEN', stream)
            if stream_len > 0 then
                local avg_size = mem_usage / stream_len
                local keep_count = math.floor((max_memory_bytes * 0.8) / avg_size)
                redis.call('XTRIM', stream, 'MAXLEN', '~', keep_count)
            end
        end
        
        return msg_id
    """
    
    def __init__(self, redis_client: redis.Redis):
        self.client = redis_client
        self.script_shas: Dict[str, str] = {}
    
    async def load_scripts(self):
        """Preload all Lua scripts to Redis server."""
        try:
            self.script_shas['claim'] = await self.client.script_load(
                self.ATOMIC_CLAIM_SCRIPT
            )
            self.script_shas['enqueue'] = await self.client.script_load(
                self.ATOMIC_ENQUEUE_SCRIPT
            )
            logger.info(
                f"[LUA_SCRIPTS] Loaded {len(self.script_shas)} scripts: "
                f"{list(self.script_shas.keys())}"
            )
        except Exception as e:
            logger.error(f"[LUA_SCRIPTS] Failed to load scripts: {e}", exc_info=True)
            raise
    
    async def atomic_claim(
        self,
        stream: str,
        group: str,
        consumer: str,
        block_ms: int
    ) -> Optional[Dict]:
        """
        Atomically claim job from stream (1 round-trip).
        
        Replaces 3 operations:
        1. xreadgroup (get job)
        2. mark processing (prevent duplicate work)
        3. status update (optional, for monitoring)
        
        Returns parsed job dict or None
        """
        try:
            result = await self.client.evalsha(
                self.script_shas['claim'],
                3,  # Number of keys
                stream, group, consumer,
                str(block_ms)
            )
            
            if not result:
                return None
            
            # Parse Redis response (same format as xreadgroup)
            return self._parse_claim_result(result)
            
        except NoScriptError:
            # Script was flushed from Redis (maintenance/restart)
            logger.warning("[LUA_SCRIPTS] Script not found, reloading...")
            await self.load_scripts()
            return await self.atomic_claim(stream, group, consumer, block_ms)
        except Exception as e:
            logger.error(f"[LUA_SCRIPTS] atomic_claim failed: {e}", exc_info=True)
            return None
    
    async def atomic_enqueue(
        self,
        stream: str,
        job_type: str,
        user_id: str,
        payload_json: str,
        priority: str,
        enqueued_at: str,
        job_id: str = "",
        process_after: str = "",
        max_memory_mb: int = 100
    ) -> Optional[str]:
        """
        Atomically enqueue job + trim stream (1 round-trip).
        
        Replaces 2 operations:
        1. xadd (add job)
        2. xtrim (prevent unbounded growth)
        
        Returns message ID or None
        """
        max_bytes = max_memory_mb * 1024 * 1024
        
        try:
            msg_id = await self.client.evalsha(
                self.script_shas['enqueue'],
                1,  # Number of keys
                stream,
                str(max_bytes),
                job_type,
                user_id,
                payload_json,
                priority,
                enqueued_at,
                job_id,
                process_after
            )
            
            # Decode if bytes
            if isinstance(msg_id, bytes):
                msg_id = msg_id.decode('utf-8')
            
            return msg_id
            
        except NoScriptError:
            logger.warning("[LUA_SCRIPTS] Script not found, reloading...")
            await self.load_scripts()
            return await self.atomic_enqueue(
                stream, job_type, user_id, payload_json, priority,
                enqueued_at, job_id, process_after, max_memory_mb
            )
        except Exception as e:
            logger.error(f"[LUA_SCRIPTS] atomic_enqueue failed: {e}", exc_info=True)
            return None
    
    def _parse_claim_result(self, result) -> Optional[Dict]:
        """Parse xreadgroup result from Lua script."""
        try:
            # Result format: [['stream_name', [[message_id, {...data}]]]]
            if not result or len(result) == 0:
                return None
            
            stream_data = result[0]
            if len(stream_data) < 2:
                return None
            
            messages = stream_data[1]
            if not messages or len(messages) == 0:
                return None
            
            message_id, data = messages[0]
            
            # Decode bytes
            if isinstance(message_id, bytes):
                message_id = message_id.decode('utf-8')
            
            # Decode data dict
            decoded_data = {}
            for i in range(0, len(data), 2):
                key = data[i]
                value = data[i + 1]
                
                if isinstance(key, bytes):
                    key = key.decode('utf-8')
                if isinstance(value, bytes):
                    value = value.decode('utf-8')
                
                decoded_data[key] = value
            
            # Parse payload JSON
            payload = json.loads(decoded_data['payload'])
            
            return {
                'job_id': decoded_data.get('job_id', message_id),
                'redis_message_id': message_id,
                'type': decoded_data['type'],
                'user_id': decoded_data['user_id'],
                'payload': payload,
                'priority': decoded_data.get('priority', 'normal'),
                'enqueued_at': float(decoded_data.get('enqueued_at', 0)),
                'process_after': decoded_data.get('process_after'),
            }
        except Exception as e:
            logger.error(f"[LUA_SCRIPTS] Failed to parse claim result: {e}", exc_info=True)
            return None

