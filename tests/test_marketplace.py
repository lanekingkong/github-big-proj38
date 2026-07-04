"""Test Suite for SkillNexus Marketplace and CLI."""

import json
import tempfile
import uuid
import os
import shutil
from pathlib import Path

import pytest

from skillnexus.core.spec import SkillSpec, SkillCategory, SkillInput
from skillnexus.marketplace.registry import (
    LocalSkillRegistry,
    SkillMarket,
    SkillMetadata,
    SkillVisibility,
    SkillReview,
)


class TestLocalSkillRegistry:
    def setup_method(self):
        self.temp_dir = tempfile.mkdtemp()
        self.registry = LocalSkillRegistry(self.temp_dir)

    def test_publish_and_get(self):
        skill = SkillSpec(
            name="test-skill",
            description="A test skill for publishing",
            category=SkillCategory.DEVELOPMENT,
            tags=["test"],
        )
        metadata = SkillMetadata(
            publisher="test-user",
            tags=["test"],
            categories=["development"],
        )
        skill_id = self.registry.publish(skill, metadata)
        assert skill_id

        retrieved = self.registry.get(skill_id)
        assert retrieved is not None
        assert retrieved["spec"]["name"] == "test-skill"
        assert retrieved["metadata"]["publisher"] == "test-user"

    def test_search_finds_by_name(self):
        skill = SkillSpec(
            name="unique-search-test",
            description="Easy to find",
            category=SkillCategory.CUSTOM,
        )
        metadata = SkillMetadata(
            tags=["unique"],
            categories=["custom"],
        )
        self.registry.publish(skill, metadata)

        results = self.registry.search("unique-search")
        assert len(results) > 0
        assert results[0]["name"] == "unique-search-test"

    def test_search_filters_by_category(self):
        skill1 = SkillSpec(
            name="dev-skill",
            description="Dev",
            category=SkillCategory.DEVELOPMENT,
        )
        skill2 = SkillSpec(
            name="data-skill",
            description="Data",
            category=SkillCategory.DATA_SCIENCE,
        )
        self.registry.publish(skill1, SkillMetadata(categories=["development"]))
        self.registry.publish(skill2, SkillMetadata(categories=["data_science"]))

        results = self.registry.search("", category="development")
        assert all("development" in r["categories"] for r in results)

    def test_download_increments_counter(self):
        skill = SkillSpec(name="download-test", description="Test")
        skill_id = self.registry.publish(skill, SkillMetadata())

        self.registry.record_download(skill_id, "user-1")
        retrieved = self.registry.get(skill_id)
        assert retrieved["metadata"]["downloads"] >= 1

    def test_delete_with_wrong_publisher_fails(self):
        skill = SkillSpec(name="protected", description="Protected")
        skill_id = self.registry.publish(
            skill, SkillMetadata(publisher="owner")
        )
        assert self.registry.delete(skill_id, "hacker") is False
        assert self.registry.delete(skill_id, "owner") is True

    def test_add_review_updates_rating(self):
        skill = SkillSpec(name="review-test", description="Test")
        skill_id = self.registry.publish(skill, SkillMetadata())

        review1 = SkillReview(
            id="r1",
            skill_id=skill_id,
            user_id="u1",
            rating=5,
            comment="Great!",
        )
        review2 = SkillReview(
            id="r2",
            skill_id=skill_id,
            user_id="u2",
            rating=3,
            comment="OK",
        )

        self.registry.add_review(review1)
        self.registry.add_review(review2)

        retrieved = self.registry.get(skill_id)
        assert retrieved["metadata"]["rating"] == 4.0
        assert retrieved["metadata"]["rating_count"] == 2


class TestSkillMarket:
    def setup_method(self):
        self.temp_dir = tempfile.mkdtemp()
        registry = LocalSkillRegistry(self.temp_dir)
        self.market = SkillMarket(registry)
        # Clear global install cache to isolate tests
        import shutil, os
        cache = os.path.expanduser("~/.skillnexus/installed")
        if os.path.exists(cache):
            shutil.rmtree(cache)
        self.market.installed_skills.clear()

    def teardown_method(self):
        if hasattr(self, 'temp_dir') and os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir, ignore_errors=True)
        cache = os.path.expanduser("~/.skillnexus/installed")
        if os.path.exists(cache):
            shutil.rmtree(cache, ignore_errors=True)

    def test_publish_and_install(self):
        skill = SkillSpec(
            name="install-test",
            description="Test installation",
            category=SkillCategory.CUSTOM,
        )
        skill_id = self.market.publish(skill, publisher="test")

        installed = self.market.install(skill_id)
        assert installed is not None
        assert installed.name == "install-test"

        listed = self.market.list_installed()
        assert len(listed) == 1

    def test_uninstall(self):
        skill = SkillSpec(name="uninstall-test", description="Test")
        skill_id = self.market.publish(skill)
        self.market.install(skill_id)
        assert self.market.uninstall(skill_id) is True
        assert self.market.uninstall("nonexistent") is False

    def test_trending(self):
        skill1 = SkillSpec(name="popular", description="Popular")
        skill2 = SkillSpec(name="unpopular", description="Unpopular")
        id1 = self.market.publish(skill1)
        id2 = self.market.publish(skill2)

        for _ in range(5):
            self.market.install(id1)

        trending = self.market.get_trending()
        assert len(trending) > 0
        assert trending[0]["name"] == "popular"

    def test_review_workflow(self):
        skill = SkillSpec(name="review-me", description="Review me")
        skill_id = self.market.publish(skill)
        self.market.install(skill_id)

        review_id = self.market.add_review(
            skill_id=skill_id,
            rating=5,
            comment="Excellent!",
            user_id="reviewer",
        )
        assert review_id

        reviews = self.market.get_reviews(skill_id)
        assert len(reviews) == 1
        assert reviews[0].rating == 5
