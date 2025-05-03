import asyncio
import aiohttp
import json
from dotenv import load_dotenv
import os

load_dotenv()

access_token = "xyz"

async def fetch_comments_for_media_items(session, media_items):
    for item in media_items:  # Process all media items
        media_id = item.get("id")
        permalink = item.get("permalink", "No permalink available")
        caption = item.get("caption", "No caption available")[:50] + "..." if item.get("caption") else "No caption"
        if not media_id:
            print(f"No media ID found for item: {item}")
            continue

        print(f"\nFetching comments for Media ID {media_id} (Permalink: {permalink}, Caption: {caption})")
        comments_fields = "id,text,username,timestamp,replies{id,text,username,timestamp}"
        comments_url = f"https://graph.instagram.com/{media_id}/comments?fields={comments_fields}&access_token={access_token}"
        
        try:
            async with session.get(comments_url) as response:
                if response.status != 200:
                    print(f"Error fetching comments for Media ID {media_id}: HTTP {response.status}")
                    print(await response.text())
                    continue
                    
                # print(f"Full API Response for Media ID {media_id}:")
                # print(f"Status: {response.status}")
                # print(f"Headers: {response.headers}")
                # try:
                #     print(f"Body: {await response.text()}")
                # except Exception as e:
                #     print(f"Error reading response body: {e}")

                comments_data = await response.json()
                if "error" in comments_data:
                    error_message = comments_data['error']['message']
                    print(f"API Error for Media ID {media_id}: {error_message}")
                    print(f"Full error details: {json.dumps(comments_data['error'], indent=2)}")
                    continue

                if comments_data.get("data"):
                    print(f"Comments for Media ID {media_id}:")
                    print(json.dumps(comments_data["data"], indent=2))
                else:
                    print("No comments found. Possible reasons: No comments, comments hidden, restricted users, or age-gated media.")

                # Handle pagination for comments
                if comments_data.get("paging") and comments_data["paging"].get("cursors"):
                    after_cursor = comments_data["paging"]["cursors"].get("after")
                    if after_cursor:
                        print(f"More comments available for Media ID {media_id}. Fetching next page...")
                        await fetch_paginated_comments(session, media_id, after_cursor, comments_fields)

        except Exception as e:
            print(f"Exception fetching comments for Media ID {media_id}: {e}")

async def fetch_paginated_comments(session, media_id, after_cursor, comments_fields):
    """Fetch additional pages of comments using the 'after' cursor."""
    paginated_url = f"https://graph.instagram.com/{media_id}/comments?fields={comments_fields}&access_token={access_token}&after={after_cursor}"
    try:
        async with session.get(paginated_url) as response:
            if response.status != 200:
                print(f"Error fetching paginated comments for Media ID {media_id}: HTTP {response.status}")
                return
           
           
            # print(f"Full API Response for Paginated Comments of Media ID {media_id}:")
            # print(f"Status: {response.status}")
            # print(f"Headers: {response.headers}")
            # try:
            #     print(f"Body: {await response.text()}")
            # except Exception as e:
            #     print(f"Error reading response body: {e}")
            

            comments_data = await response.json()
            if "error" in comments_data:
                print(f"API Error for paginated comments Media ID {media_id}: {comments_data['error']['message']}")
                return

            if comments_data.get("data"):
                print(f"\nPaginated Comments for Media ID {media_id}:")
                print(json.dumps(comments_data["data"], indent=2))
            else:
                print("No more comments in this page.")

    except Exception as e:
        print(f"Exception fetching paginated comments for Media ID {media_id}: {e}")

async def fetch_all_media(session, media_url, access_token):
    """Fetch all media items across multiple pages."""
    media_items = []
    current_url = media_url

    while current_url:
        try:
            async with session.get(current_url) as response:
                if response.status != 200:
                    print(f"Error fetching media data: HTTP {response.status}")
                    print(await response.text())
                    return media_items

                media_data = await response.json()
                if "error" in media_data:
                    print(f"API Error fetching media data: {media_data['error']['message']}")
                    return media_items

                if "data" in media_data:
                    media_items.extend(media_data["data"])
                    print(f"Fetched {len(media_data['data'])} media items. Total so far: {len(media_items)}")

                # Check for next page
                current_url = media_data.get("paging", {}).get("next")
                if not current_url:
                    print(f"All media items fetched. Total: {len(media_items)}")
                    break

        except Exception as e:
            print(f"Exception fetching media: {e}")
            break

    return media_items

async def analyze_instagram():
    user_id = "9613325708734872"

    async with aiohttp.ClientSession() as session:
        try:
            # Fetch user data
            user_fields = "id,user_id,username,name,account_type,profile_picture_url,followers_count,follows_count,media_count"
            user_url = f"https://graph.instagram.com/me?fields={user_fields}&access_token={access_token}"
            async with session.get(user_url) as user_response:
                if user_response.status != 200:
                    print(f"Error fetching user data: HTTP {user_response.status}")
                    print(await user_response.text())
                    return
                user_data = await user_response.json()
                if "error" in user_data:
                    print(f"API Error fetching user data: {user_data['error']['message']}")
                    return
                print('User Data:', json.dumps(user_data, indent=2))
                expected_media_count = user_data.get("media_count", 0)

            # Fetch all media data
            media_fields = "id,caption,media_type,media_url,permalink,thumbnail_url,username"
            media_url = f"https://graph.instagram.com/me/media?fields={media_fields}&access_token={access_token}"
            media_items = await fetch_all_media(session, media_url, access_token)

            if media_items:
                print(f"Total media items fetched: {len(media_items)}. Expected: {expected_media_count}")
                if len(media_items) != expected_media_count:
                    print("Warning: Fetched media count does not match user media_count. Possible API limitation or hidden media.")
                await fetch_comments_for_media_items(session, media_items)
            else:
                print("No media items found.")

        except Exception as e:
            print(f"General error in analyze_instagram: {e}")

if __name__ == "__main__":
    asyncio.run(analyze_instagram())