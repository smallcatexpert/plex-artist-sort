# Contributor instructions

Keep the application a single Python CLI. Preserve dry-run defaults and require
`--apply` for every write. Restrict edits to the artist sort field and its lock.
Never use production servers, real tokens, databases or user media for tests.

Run the unit suite and isolated live test described in COMPATIBILITY.md before
committing. Check staged files for secrets and validate workflows with actionlint.
Keep README examples in sync. Record dated live results separately from mocks.
Only advance the verified build and API pins after reviewing successful live runs.
Update CHANGELOG.md and use Semantic Versioning for releases.

## Repository checks and documentation

Review CLI flags, installer and User Scripts behavior, dependencies, supported Python and Plex versions, .env.example settings, lock semantics, backups and rollback. Update usage examples as behavior changes. Cross-check README defaults against argparse, requirements.txt and the verified constants, and keep COMPATIBILITY.md evidence separate from installation guidance.

## Every pull request

For every pull request, review README.md and all affected documentation against the proposed source and configuration. Update them in the same PR whenever functionality, configuration, dependencies, architecture or usage changes. Never change working settings just to match prose.

Remove obsolete claims and distinguish plans from implemented behavior. Keep the README concise and organized. Use inventory tables where useful and link longer guides separately. Never expose credentials, tokens, passwords, API keys or other secrets in examples, diffs, logs or PRs.

Before completion, verify paths, links and examples, run the relevant checks above and review the staged diff for secrets. Run `git diff --cached --check`. In the PR description summarize documentation updates or briefly explain why none were needed. Report checks and any validation gaps.
