# Development

Each skill has an `apm.yml` with its version, authors, license, and dependencies. When you change what a skill does, raise the `version` there in the same pull request: the major version if people have to change how they use the skill, the minor version for new or changed behavior, and the patch version for a clarification. Also raise the version of its plugin in `.claude-plugin/marketplace.json`. A plugin that holds only that skill has the same version.

Merging a new version to `main` releases it. The [tag-skills](../.github/workflows/tag-skills.yml) workflow creates the tag that APM looks for, `<skill>--v<version>`, so do not create these tags by hand. Do not tag the repository as a whole either (`v0.1.0` or `0.1.0`), because APM would take that for a version of every skill. A tag is never moved, so if another pull request has released your version in the meantime, raise it again before you merge. Otherwise people who install by version do not get your change.

A new skill needs an `apm.yml` that starts at `0.1.0`, a place in `.claude-plugin/marketplace.json`, and a section in the README. Also add its folder to the `apm` and `security-llm` commands in [tox.ini](../tox.ini).

The tests for `nwb-convert` are described in [tests/nwb-convert/README.md](../tests/nwb-convert/README.md).

Every pull request runs these checks, which you can run yourself with [tox](https://tox.wiki/) and Python 3.12:

```bash
tox -e validate,apm,security-static,security-deps
```

| Environment | What it checks |
|---|---|
| `validate` | Skill frontmatter, links to bundled files, the plugin marketplace, and every bundled file for prompt injection phrases, invisible characters, downloads piped into a shell, secrets outside code blocks, and home directory paths ([ci/validate_skills.py](../ci/validate_skills.py)) |
| `apm` | Each `apm.yml` ([tests/apm](../tests/apm)), and that APM can install the skills with their dependencies |
| `security-static` | [Cisco's skill-scanner](https://github.com/cisco-ai-defense/skill-scanner), for prompt injection, data exfiltration, and unsafe commands. High and critical findings fail. Reviewed false positives are in [ci/scan-policy.yaml](../ci/scan-policy.yaml). |
| `security-deps` | Known vulnerabilities in the packages that the checks install |
| `security-llm` | A read-only review of each skill by Claude, with the [script](https://github.com/con/skills/blob/master/ci/security_review.py) and [prompt](https://github.com/con/skills/blob/master/skills/skill-security-review/SKILL.md) of con/skills, at the commit that [tox.ini](../tox.ini) names. It needs Claude Code and `ANTHROPIC_API_KEY`, so CI does not run it. For a change from outside the project, run it from a checkout of `main` on the skills in the pull request's checkout, so that the change cannot alter the review or read the key: `tox -e security-llm -- /path/to/pr/nwb-convert /path/to/pr/ndx-builder` |

Passing checks do not guarantee that a skill is safe. The checks are adapted from [con/skills](https://github.com/con/skills).

## History

These skills were developed by [CatalystNeuro](https://www.catalystneuro.com/) in [catalystneuro/claude-skills](https://github.com/catalystneuro/claude-skills) and moved here with their commit history. Earlier pull requests and issues are in that repository.
