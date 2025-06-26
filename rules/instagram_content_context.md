# Content Context System

## Overview

The Content Context System enables users to discuss specific content items (Instagram posts, YouTube videos, Gmail threads) with the AI by passing the complete Convex database documents through a Zustand store instead of URL-encoded context.

## Problem Solved

**Before**: Content discussion used URL-encoded context with limited data and URL length restrictions
**After**: Full Convex documents are passed through a persistent Zustand store, providing complete data access

## Architecture

### Frontend Components

- **Zustand Store**: `content-context-store.ts` - Persists full Convex documents
- **Content Cards**: `InstagramCard.tsx`, `YouTubeCard.tsx`, `GmailCard.tsx` - Set context and navigate to chat
- **Content Modals**: `InstagramModal.tsx`, `YoutubeModal.tsx`, `GmailModal.tsx` - Display detailed content and set context
- **Analytics Hooks**: `useInstagramAnalytics.ts`, `useYouTubeAnalytics.ts`, `useGmailAnalytics.ts` - Fetch and map Convex data

### Backend Components

- **Chat Route**: `chat.py` - Detects content context and routes to appropriate agents
- **Content Agents**: Platform-specific agents for Instagram, YouTube, and Gmail discussions

## Data Flow

### 1. Content Discovery

```
Convex Database → Analytics Hooks → Content Cards → User clicks "Discuss"
```

### 2. Context Storage

```
Content Card/Modal → set[Platform]Context() → Zustand Store → Navigate to Chat
```

### 3. Context Retrieval

```
Chat Page → useContentContextStore → Chat Hook → API Utils → Backend
```

### 4. Agent Processing

```
Backend → Detect Platform → Extract Context → Route to Agent → Return Response
```

## Platform-Specific Implementations

### Instagram

- **Data Source**: `instagramPosts` Convex collection
- **Key Fields**: `postId`, `caption`, `media`, `insights`, `comments`, `analysis`
- **Context Structure**: Full Convex document with nested data

### YouTube

- **Data Source**: `youtubeVideos` Convex collection
- **Key Fields**: `videoId`, `snippet`, `statistics`, `analysis`
- **Context Structure**: Full Convex document with video metadata

### Gmail

- **Data Source**: `gmailThreads` Convex collection
- **Key Fields**: `threadId`, `subject`, `messages`, `analysis`
- **Data Cleaning**: Frontend cleans raw Gmail API data before storing
- **Context Structure**: Cleaned messages with only relevant fields (subject, from, to, date, body)

## Gmail Data Cleaning Process

### Problem

Raw Gmail API data contains:

- Full HTML email bodies (often base64 encoded)
- Technical headers and metadata
- Large payloads that can cause token limits

### Solution

Frontend cleaning function (`cleanGmailThread`) extracts only relevant data:

```typescript
// Before cleaning (raw Gmail API data)
{
  data: {
    messages: [{
      body: "<!DOCTYPE html>...", // Huge HTML
      payload: { headers: [...], body: {...} },
      headers: [...], // Technical metadata
      // ... lots of technical fields
    }]
  }
}

// After cleaning (relevant data only)
{
  threadId: "gmail_thread_id",
  subject: "Email Subject",
  messages: [{
    subject: "Email Subject",
    from: "sender@example.com",
    to: "recipient@example.com",
    date: "Wed, 11 Jun 2025 04:20:14 +0000",
    snippet: "Email preview...",
    body: "Plain text email content..." // Cleaned from HTML
  }]
}
```

### Benefits

- **Reduced Token Usage**: Only relevant data sent to agent
- **Better Performance**: Faster processing and response times
- **Cleaner Context**: Agent receives human-readable content
- **No Recursion Issues**: Eliminates complex nested structures

## Key Benefits

1. **Complete Data Access**: Full Convex documents provide comprehensive context
2. **Persistent Context**: Zustand store maintains context across page navigation
3. **No URL Limits**: Eliminates URL encoding restrictions
4. **Platform Flexibility**: Supports Instagram, YouTube, and Gmail with unified interface
5. **Data Optimization**: Gmail data cleaning prevents token limit issues
6. **Extensible**: Easy to add new platforms following the same pattern

## Implementation Highlights

- **Type Safety**: Full TypeScript support with Convex document types
- **Error Handling**: Graceful fallbacks for missing or malformed data
- **Debugging**: Comprehensive logging throughout the data flow
- **Performance**: Optimized data structures and cleaning processes

## Usage

1. **Content Analytics**: Browse content in the analytics dashboard
2. **Discuss Content**: Click "Discuss" on any content item
3. **Chat Interface**: Context is automatically loaded in the chat
4. **AI Discussion**: Agent has full context for intelligent responses

## Troubleshooting

### Missing Context

- Check Zustand store persistence
- Verify content context is set before navigation
- Review browser console for errors

### Gmail Data Issues

- Ensure `cleanGmailThread` function is working
- Check for base64 decoding errors
- Verify message structure after cleaning

### Backend Errors

- Review chat route platform detection
- Check context extraction logic
- Verify agent routing

## Future Enhancements

- **Real-time Updates**: Live context updates as content changes
- **Context History**: Track and manage multiple content contexts
- **Advanced Cleaning**: More sophisticated data cleaning for other platforms
- **Context Sharing**: Share content contexts between users

## Summary

The Content Context System provides a unified, robust foundation for content discussions across all platforms. By using Zustand stores and full Convex documents, it eliminates data limitations while providing comprehensive debugging and extensibility for future enhancements.
