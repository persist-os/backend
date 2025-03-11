from pydantic import BaseModel, Field
from typing import List, Optional, Dict
from datetime import datetime

class ApiKey(BaseModel):
    creationTime: float = Field(alias="_creationTime")
    id: str = Field(alias="_id")
    createdAt: int
    creatorId: str
    expiresAt: int
    isActive: bool
    key: str
    name: str
    permissions: List[str]

    class Config:
        populate_by_name = True

class SocialAccountMetadata(BaseModel):
    bio: str
    engagement: float
    followers: int
    lastPostDate: int
    posts: int

class SocialAccount(BaseModel):
    creationTime: float = Field(alias="_creationTime")
    id: str = Field(alias="_id")
    creatorId: str
    isActive: bool
    lastScraped: int
    metadata: SocialAccountMetadata
    platform: str
    username: str

    class Config:
        populate_by_name = True

class Creator(BaseModel):
    creationTime: float = Field(alias="_creationTime")
    id: str = Field(alias="_id")
    apiKey: str
    apiKeys: List[ApiKey] = []
    createdAt: int
    email: str
    isActive: bool
    name: str
    socialAccounts: List[SocialAccount] = []
    updatedAt: int

    class Config:
        populate_by_name = True

    def to_context_dict(self) -> Dict:
        """Convert the creator object to a simplified dictionary for agent context"""
        return {
            "creator_id": self.id,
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