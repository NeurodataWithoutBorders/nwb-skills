#!/usr/bin/env python3
"""Create the Git tag of every skill version that has none yet.

Each `<skill>/apm.yml` declares a `name` and a `version`. APM resolves a version that a user
asks for (`nwb-convert#0.2.0`, or a range such as `^0.2.0`) only against Git tags, and for a
skill in a subdirectory it looks for `<skill>--v<version>`. This script creates the missing
tags at one commit. It never moves or deletes a tag.

Run by `.github/workflows/tag-skills.yml` on pushes to `main`. Needs `gh` with a token that has
`contents: write` (`--dry-run` only reads).

Adapted from ci/tag_skills.py in https://github.com/con/skills
Copyright (c) 2026 Center for Open Neuroscience, MIT License
"""

import argparse
import os
import re
import subprocess
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
SEMVER = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")


def find_skills(repo):
    """The directory of every skill in the repository."""
    return sorted(path.parent for path in repo.glob("*/SKILL.md"))


def wanted_tags(repo):
    """The tag of each skill's current version."""
    tags = []
    for skill in find_skills(repo):
        manifest = yaml.safe_load((skill / "apm.yml").read_text())
        name, version = manifest["name"], manifest["version"]
        # APM takes the name in the tag from the directory, and the version has to be a string:
        # unquoted, 0.10 would be read as 0.1.
        if name != skill.name:
            raise ValueError(f"{skill.name}/apm.yml: name {name!r} is not the directory name")
        if not isinstance(version, str) or not SEMVER.fullmatch(version):
            raise ValueError(f"{skill.name}/apm.yml: version {version!r} is not a MAJOR.MINOR.PATCH string")
        tags.append(f"{name}--v{version}")
    return tags


def gh_api(*args):
    return subprocess.run(["gh", "api", *args], check=True, stdout=subprocess.PIPE, text=True).stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repository", default=os.environ.get("GITHUB_REPOSITORY"), help="owner/name")
    parser.add_argument("--commit", default=os.environ.get("GITHUB_SHA"), help="full SHA to tag")
    parser.add_argument("--dry-run", action="store_true", help="only list the missing tags")
    args = parser.parse_args()
    if not args.repository or not re.fullmatch(r"[0-9a-f]{40}", args.commit or ""):
        parser.error("need --repository owner/name and --commit with a full SHA")

    refs = gh_api("--paginate", f"repos/{args.repository}/git/matching-refs/tags", "--jq", ".[].ref")
    existing = {ref.removeprefix("refs/tags/") for ref in refs.split()}
    missing = [tag for tag in wanted_tags(REPO) if tag not in existing]
    if not missing:
        print("Every skill version is tagged already.")
    for tag in missing:
        if args.dry_run:
            print(f"would create {tag} at {args.commit}")
            continue
        gh_api(f"repos/{args.repository}/git/refs", "-f", f"ref=refs/tags/{tag}", "-f", f"sha={args.commit}")
        print(f"created {tag} at {args.commit}")


if __name__ == "__main__":
    main()
