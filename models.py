from pydantic import BaseModel
from typing import List, Optional, Dict
from datetime import datetime

class ApiKey(BaseModel):
    _creationTime: float
    _id: str
    createdAt: int
    creatorId: str
    expiresAt: int
    isActive: bool
    key: str
    name: str
    permissions: List[str]

class SocialAccountMetadata(BaseModel):
    bio: str
    engagement: float
    followers: int
    lastPostDate: int
    posts: int

class SocialAccount(BaseModel):
    _creationTime: float
    _id: str
    creatorId: str
    isActive: bool
    lastScraped: int
    metadata: SocialAccountMetadata
    platform: str
    username: str

class Creator(BaseModel):
    _creationTime: float
    _id: str
    apiKey: str
    apiKeys: List[ApiKey] = []
    createdAt: int
    email: str
    isActive: bool
    name: str
    socialAccounts: List[SocialAccount] = []
    updatedAt: int

    def to_context_dict(self) -> Dict:
        """Convert the creator object to a simplified dictionary for agent context"""
        return {
            "creator_id": self._id,
            "name": self.name,
            "email": self.email,
            "is_active": self.isActive,
            "created_at": datetime.fromtimestamp(self.createdAt / 1000).isoformat(),
            "updated_at": datetime.fromtimestamp(self.updatedAt / 1000).isoformat(),
            "social_accounts": [
                {
                    "platform": account.platform,
                    "username": account.username,
                    "is_active": account.isActive,
                    "last_scraped": datetime.fromtimestamp(account.lastScraped / 1000).isoformat(),
                    "stats": {
                        "followers": account.metadata.followers,
                        "posts": account.metadata.posts,
                        "engagement_rate": account.metadata.engagement,
                        "last_post_date": datetime.fromtimestamp(account.metadata.lastPostDate / 1000).isoformat(),
                    },
                    "bio": account.metadata.bio
                }
                for account in self.socialAccounts
            ] if self.socialAccounts else [] 
        } 