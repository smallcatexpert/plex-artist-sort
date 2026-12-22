# Contributor instructions

Keep the application a single Python CLI. Preserve dry-run defaults and require
`--apply` for every write. Restrict edits to the artist sort field and its lock.
Never use production servers, real tokens, databases or user media for tests.

Run the unit suite and isolated live test described in COMPATIBILITY.md before
committing. Check staged files for secrets and validate workflows with actionlint.
Keep README examples in sync. Record dated live results separately from mocks.
Only advance the verified build and API pins after reviewing successful live runs.
Update CHANGELOG.md and use Semantic Versioning for releases.
