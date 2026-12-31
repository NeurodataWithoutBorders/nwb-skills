"""Each skill's `apm.yml` is a complete APM manifest and agrees with the plugin marketplace."""

import json
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ci"))
from tag_skills import REPO, SEMVER, find_skills  # noqa: E402

PLUGINS = json.loads((REPO / ".claude-plugin/marketplace.json").read_text())["plugins"]


@pytest.fixture(params=find_skills(REPO), ids=lambda skill: skill.name)
def skill(request):
    return request.param


@pytest.fixture()
def manifest(skill):
    return yaml.safe_load((skill / "apm.yml").read_text())


@pytest.fixture()
def frontmatter(skill):
    return yaml.safe_load((skill / "SKILL.md").read_text().split("---\n")[1])


def test_identity(skill, manifest, frontmatter):
    assert manifest["name"] == frontmatter["name"] == skill.name
    assert isinstance(manifest["version"], str) and SEMVER.fullmatch(manifest["version"])
    assert manifest["type"] == "skill"


def test_metadata(manifest, frontmatter):
    assert manifest["author"].strip()
    assert manifest["license"].strip()
    # SKILL.md has the same description, and may go on to tell an agent when to use the skill.
    assert manifest["description"].strip()
    assert " ".join(frontmatter["description"].split()).startswith(manifest["description"])
    # APM reads these from apm.yml only, so a copy in SKILL.md would go stale unnoticed.
    assert not {"version", "author", "license"} & (frontmatter.keys() | frontmatter.get("metadata", {}).keys())


def test_dependencies_can_be_pinned(manifest):
    """With a branch as `ref`, a project could not choose another version of the dependency."""
    for entry in manifest.get("dependencies", {}).get("apm", []):
        assert entry.get("ref", "^").startswith(("^", "~"))


def test_tox_installs_skill(skill):
    assert f"{{toxinidir}}/{skill.name}" in (REPO / "tox.ini").read_text()


def test_marketplace_agrees(skill, manifest):
    """The skill is in exactly one plugin, which has the skill's version if it holds nothing else."""
    (plugin,) = [plugin for plugin in PLUGINS if f"./{skill.name}" in plugin["skills"]]
    if len(plugin["skills"]) == 1:
        assert plugin["version"] == manifest["version"]
