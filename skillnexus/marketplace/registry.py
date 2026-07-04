"""
SkillMarket — decentralized registry for discovering, rating, and sharing skills.

Provides a marketplace for USF skills with search, ratings, reviews,
and dependency management. Supports both public registry and private
enterprise skill catalogs.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional

from skillnexus.core.spec import SkillSpec

logger = logging.getLogger(__name__)


class SkillVisibility(str, Enum):
    PUBLIC = "public"
    UNLISTED = "unlisted"
    PRIVATE = "private"
    ENTERPRISE = "enterprise"


@dataclass
class SkillMetadata:
    """Extended metadata for marketplace listings."""
    downloads: int = 0
    rating: float = 0.0
    rating_count: int = 0
    last_updated: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    published_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    publisher: str = "anonymous"
    publisher_url: str = ""
    license: str = "MIT"
    visibility: SkillVisibility = SkillVisibility.PUBLIC
    verified: bool = False
    featured: bool = False
    tags: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)
    compatible_platforms: list[str] = field(default_factory=lambda: ["claude", "cursor", "gpt"])
    min_skillnexus_version: str = "1.0.0"


@dataclass
class SkillReview:
    """User review/rating for a skill."""
    id: str
    skill_id: str
    user_id: str
    rating: int  # 1-5
    comment: str = ""
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    helpful_count: int = 0
    version_tested: str = ""


@dataclass
class SkillInstallation:
    """Record of a skill installation."""
    skill_id: str
    user_id: str
    installed_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    version: str = ""
    platform: str = ""


class BaseSkillRegistry:
    """Abstract base class for skill registries."""
    
    def search(
        self,
        query: str,
        category: Optional[str] = None,
        tags: Optional[list[str]] = None,
        min_rating: float = 0.0,
        limit: int = 20,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Search for skills in the registry."""
        raise NotImplementedError
    
    def get(self, skill_id: str) -> Optional[dict[str, Any]]:
        """Get a skill by ID."""
        raise NotImplementedError
    
    def publish(self, skill_spec: SkillSpec, metadata: SkillMetadata) -> str:
        """Publish a skill to the registry."""
        raise NotImplementedError
    
    def update(self, skill_id: str, skill_spec: SkillSpec, metadata: SkillMetadata) -> bool:
        """Update an existing skill."""
        raise NotImplementedError
    
    def delete(self, skill_id: str, publisher: str) -> bool:
        """Delete a skill from the registry."""
        raise NotImplementedError
    
    def download(self, skill_id: str) -> Optional[SkillSpec]:
        """Download a skill specification."""
        raise NotImplementedError
    
    def record_download(self, skill_id: str, user_id: str) -> None:
        """Record a download for analytics."""
        raise NotImplementedError
    
    def add_review(self, review: SkillReview) -> str:
        """Add a review/rating for a skill."""
        raise NotImplementedError
    
    def get_reviews(self, skill_id: str, limit: int = 10) -> list[SkillReview]:
        """Get reviews for a skill."""
        raise NotImplementedError


class LocalSkillRegistry(BaseSkillRegistry):
    """
    Local filesystem-based skill registry.
    
    Stores skills as JSON files in a directory structure. Suitable for
    personal use or small teams.
    """
    
    def __init__(self, registry_path: str = "./skill_registry"):
        self.registry_path = registry_path
        self.skills_dir = os.path.join(registry_path, "skills")
        self.reviews_dir = os.path.join(registry_path, "reviews")
        self.stats_file = os.path.join(registry_path, "stats.json")
        os.makedirs(self.skills_dir, exist_ok=True)
        os.makedirs(self.reviews_dir, exist_ok=True)
        self._load_stats()
    
    def _skill_path(self, skill_id: str) -> str:
        return os.path.join(self.skills_dir, f"{skill_id}.json")
    
    def _review_path(self, skill_id: str) -> str:
        return os.path.join(self.reviews_dir, f"{skill_id}.json")
    
    def _load_stats(self) -> None:
        if os.path.exists(self.stats_file):
            with open(self.stats_file, "r", encoding="utf-8") as f:
                self.stats = json.load(f)
        else:
            self.stats = {"total_skills": 0, "total_downloads": 0}
    
    def _save_stats(self) -> None:
        with open(self.stats_file, "w", encoding="utf-8") as f:
            json.dump(self.stats, f, indent=2)
    
    def search(
        self,
        query: str,
        category: Optional[str] = None,
        tags: Optional[list[str]] = None,
        min_rating: float = 0.0,
        limit: int = 20,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        import re
        
        results = []
        query_lower = query.lower()
        
        for filename in os.listdir(self.skills_dir):
            if not filename.endswith(".json"):
                continue
            
            skill_path = os.path.join(self.skills_dir, filename)
            with open(skill_path, "r", encoding="utf-8") as f:
                skill_data = json.load(f)
            
            skill_spec = skill_data.get("spec", {})
            metadata = skill_data.get("metadata", {})
            
            # Basic filtering
            if min_rating > 0 and metadata.get("rating", 0) < min_rating:
                continue
            
            if category and category not in metadata.get("categories", []):
                continue
            
            if tags and not any(tag in metadata.get("tags", []) for tag in tags):
                continue
            
            # Search in name, description, tags
            search_fields = [
                skill_spec.get("name", ""),
                skill_spec.get("description", ""),
                " ".join(metadata.get("tags", [])),
            ]
            search_text = " ".join(search_fields).lower()
            
            if query_lower in search_text or not query:
                # Calculate relevance score
                score = 0
                if query_lower in skill_spec.get("name", "").lower():
                    score += 10
                if query_lower in skill_spec.get("description", "").lower():
                    score += 5
                for tag in metadata.get("tags", []):
                    if query_lower in tag.lower():
                        score += 3
                
                results.append({
                    "id": skill_spec.get("id", ""),
                    "name": skill_spec.get("name", ""),
                    "description": skill_spec.get("description", ""),
                    "rating": metadata.get("rating", 0.0),
                    "downloads": metadata.get("downloads", 0),
                    "publisher": metadata.get("publisher", ""),
                    "tags": metadata.get("tags", []),
                    "categories": metadata.get("categories", []),
                    "relevance_score": score,
                    "spec": skill_spec,
                    "metadata": metadata,
                })
        
        # Sort by relevance, then rating, then downloads
        results.sort(key=lambda x: (
            -x["relevance_score"],
            -x["rating"],
            -x["downloads"]
        ))
        
        return results[offset:offset + limit]
    
    def get(self, skill_id: str) -> Optional[dict[str, Any]]:
        skill_path = self._skill_path(skill_id)
        if not os.path.exists(skill_path):
            return None
        
        with open(skill_path, "r", encoding="utf-8") as f:
            return json.load(f)
    
    def publish(self, skill_spec: SkillSpec, metadata: SkillMetadata) -> str:
        skill_data = {
            "spec": skill_spec.to_dict(),
            "metadata": {
                **metadata.__dict__,
                "published_at": datetime.utcnow().isoformat(),
                "last_updated": datetime.utcnow().isoformat(),
            },
        }
        
        skill_path = self._skill_path(skill_spec.id)
        with open(skill_path, "w", encoding="utf-8") as f:
            json.dump(skill_data, f, indent=2, ensure_ascii=False)
        
        self.stats["total_skills"] += 1
        self._save_stats()
        
        return skill_spec.id
    
    def update(self, skill_id: str, skill_spec: SkillSpec, metadata: SkillMetadata) -> bool:
        existing = self.get(skill_id)
        if not existing:
            return False
        
        skill_data = {
            "spec": skill_spec.to_dict(),
            "metadata": {
                **existing["metadata"],
                **metadata.__dict__,
                "last_updated": datetime.utcnow().isoformat(),
            },
        }
        
        skill_path = self._skill_path(skill_id)
        with open(skill_path, "w", encoding="utf-8") as f:
            json.dump(skill_data, f, indent=2, ensure_ascii=False)
        
        return True
    
    def delete(self, skill_id: str, publisher: str) -> bool:
        skill_data = self.get(skill_id)
        if not skill_data:
            return False
        
        # Check publisher permission
        if skill_data["metadata"].get("publisher") != publisher:
            return False
        
        skill_path = self._skill_path(skill_id)
        os.remove(skill_path)
        
        self.stats["total_skills"] = max(0, self.stats["total_skills"] - 1)
        self._save_stats()
        
        return True
    
    def download(self, skill_id: str) -> Optional[SkillSpec]:
        skill_data = self.get(skill_id)
        if not skill_data:
            return None
        
        spec_dict = skill_data["spec"]
        return SkillSpec.from_dict(spec_dict)
    
    def record_download(self, skill_id: str, user_id: str) -> None:
        skill_data = self.get(skill_id)
        if not skill_data:
            return
        
        skill_data["metadata"]["downloads"] = skill_data["metadata"].get("downloads", 0) + 1
        self.stats["total_downloads"] = self.stats.get("total_downloads", 0) + 1
        
        skill_path = self._skill_path(skill_id)
        with open(skill_path, "w", encoding="utf-8") as f:
            json.dump(skill_data, f, indent=2, ensure_ascii=False)
        
        self._save_stats()
    
    def add_review(self, review: SkillReview) -> str:
        reviews = self.get_reviews(review.skill_id, limit=1000)
        reviews.append(review)
        
        review_path = self._review_path(review.skill_id)
        with open(review_path, "w", encoding="utf-8") as f:
            json.dump([r.__dict__ for r in reviews], f, indent=2, ensure_ascii=False)
        
        # Update skill rating
        skill_data = self.get(review.skill_id)
        if skill_data:
            all_reviews = self.get_reviews(review.skill_id, limit=1000)
            if all_reviews:
                avg_rating = sum(r.rating for r in all_reviews) / len(all_reviews)
                skill_data["metadata"]["rating"] = round(avg_rating, 1)
                skill_data["metadata"]["rating_count"] = len(all_reviews)
                
                skill_path = self._skill_path(review.skill_id)
                with open(skill_path, "w", encoding="utf-8") as f:
                    json.dump(skill_data, f, indent=2, ensure_ascii=False)
        
        return review.id
    
    def get_reviews(self, skill_id: str, limit: int = 10) -> list[SkillReview]:
        review_path = self._review_path(skill_id)
        if not os.path.exists(review_path):
            return []
        
        with open(review_path, "r", encoding="utf-8") as f:
            review_dicts = json.load(f)
        
        reviews = []
        for rd in review_dicts[:limit]:
            reviews.append(SkillReview(
                id=rd.get("id", ""),
                skill_id=rd.get("skill_id", ""),
                user_id=rd.get("user_id", ""),
                rating=rd.get("rating", 0),
                comment=rd.get("comment", ""),
                created_at=rd.get("created_at", ""),
                helpful_count=rd.get("helpful_count", 0),
                version_tested=rd.get("version_tested", ""),
            ))
        
        return reviews


class SkillMarket:
    """
    Main marketplace interface for discovering and managing skills.
    
    Provides search, installation, rating, and discovery features.
    Can use local registry, remote API, or hybrid backend.
    """
    
    def __init__(self, registry: Optional[BaseSkillRegistry] = None):
        self.registry = registry or LocalSkillRegistry()
        self.installed_skills: dict[str, SkillSpec] = {}
        self._load_installed()
    
    def _load_installed(self) -> None:
        """Load installed skills from local cache."""
        cache_dir = os.path.expanduser("~/.skillnexus/installed")
        if not os.path.exists(cache_dir):
            return
        
        for filename in os.listdir(cache_dir):
            if not filename.endswith(".json"):
                continue
            
            skill_path = os.path.join(cache_dir, filename)
            try:
                with open(skill_path, "r", encoding="utf-8") as f:
                    skill_dict = json.load(f)
                skill = SkillSpec.from_dict(skill_dict)
                self.installed_skills[skill.id] = skill
            except Exception as e:
                logger.debug(f"Failed to load installed skill {filename}: {e}")
    
    def _save_installed(self, skill: SkillSpec) -> None:
        """Save installed skill to local cache."""
        cache_dir = os.path.expanduser("~/.skillnexus/installed")
        os.makedirs(cache_dir, exist_ok=True)
        
        skill_path = os.path.join(cache_dir, f"{skill.id}.json")
        with open(skill_path, "w", encoding="utf-8") as f:
            json.dump(skill.to_dict(), f, indent=2, ensure_ascii=False)
    
    def search(
        self,
        query: str = "",
        category: Optional[str] = None,
        tags: Optional[list[str]] = None,
        min_rating: float = 0.0,
        limit: int = 20,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Search for skills in the marketplace."""
        return self.registry.search(query, category, tags, min_rating, limit, offset)
    
    def get_skill(self, skill_id: str) -> Optional[dict[str, Any]]:
        """Get detailed information about a skill."""
        return self.registry.get(skill_id)
    
    def install(self, skill_id: str, user_id: str = "anonymous") -> Optional[SkillSpec]:
        """Install a skill from the marketplace."""
        skill = self.registry.download(skill_id)
        if not skill:
            return None
        
        self.installed_skills[skill.id] = skill
        self._save_installed(skill)
        self.registry.record_download(skill_id, user_id)
        
        return skill
    
    def uninstall(self, skill_id: str) -> bool:
        """Uninstall a skill."""
        if skill_id not in self.installed_skills:
            return False
        
        cache_dir = os.path.expanduser("~/.skillnexus/installed")
        skill_path = os.path.join(cache_dir, f"{skill_id}.json")
        
        if os.path.exists(skill_path):
            os.remove(skill_path)
        
        del self.installed_skills[skill_id]
        return True
    
    def list_installed(self) -> list[SkillSpec]:
        """List all installed skills."""
        return list(self.installed_skills.values())
    
    def get_installed(self, skill_id: str) -> Optional[SkillSpec]:
        """Get an installed skill by ID."""
        return self.installed_skills.get(skill_id)
    
    def publish(
        self,
        skill: SkillSpec,
        visibility: SkillVisibility = SkillVisibility.PUBLIC,
        publisher: str = "anonymous",
        license: str = "MIT",
        tags: Optional[list[str]] = None,
        categories: Optional[list[str]] = None,
    ) -> str:
        """Publish a skill to the marketplace."""
        metadata = SkillMetadata(
            publisher=publisher,
            license=license,
            visibility=visibility,
            tags=tags or skill.tags,
            categories=categories or [skill.category.value],
        )
        
        return self.registry.publish(skill, metadata)
    
    def add_review(
        self,
        skill_id: str,
        rating: int,
        comment: str = "",
        user_id: str = "anonymous",
        version_tested: str = "",
    ) -> str:
        """Add a review/rating for a skill."""
        review_id = hashlib.md5(
            f"{skill_id}_{user_id}_{time.time()}".encode()
        ).hexdigest()[:12]
        
        review = SkillReview(
            id=review_id,
            skill_id=skill_id,
            user_id=user_id,
            rating=rating,
            comment=comment,
            version_tested=version_tested,
        )
        
        return self.registry.add_review(review)
    
    def get_reviews(self, skill_id: str, limit: int = 10) -> list[SkillReview]:
        """Get reviews for a skill."""
        return self.registry.get_reviews(skill_id, limit)
    
    def get_trending(self, days: int = 7, limit: int = 10) -> list[dict[str, Any]]:
        """Get trending skills (most downloaded recently)."""
        # Simple implementation - just return most downloaded
        all_skills = self.registry.search("", limit=100)
        all_skills.sort(key=lambda x: x.get("downloads", 0), reverse=True)
        return all_skills[:limit]
    
    def get_featured(self) -> list[dict[str, Any]]:
        """Get featured skills."""
        all_skills = self.registry.search("", limit=50)
        featured = [s for s in all_skills if s.get("metadata", {}).get("featureed", False)]
        return featured[:10]
