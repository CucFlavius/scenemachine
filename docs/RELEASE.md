# Releasing SceneMachine

- Review the Retail data and compatibility together. The TOC interface must match
  the build pinned in the workflow and recorded in `docs/retail-data.json`. Its five LF-normalized hashes
  describe the reviewed data. Refresh the manifest when regenerating, never to
  work around a checksum mismatch. The current manifest notes the 1,896 still-live
  animation records retained from the last release when local archive reads failed.
- Run the preview workflow on the branch or PR. It invokes pinned BigWigs Packager
  with uploads disabled and checks the ZIP, paths, Lua and linked XML. Download
  the artifact and smoke-test its exact addon folder in Retail before tagging.
- Create GitHub environment `curseforge-release`, add `CF_API_TOKEN` there (never a
  repository secret), require reviewer approval where supported, and restrict
  deployments to the version tag patterns `Beta-*` and `v*`. Protect release
  tag names with a GitHub tag ruleset where supported.
- After approval, an explicit tag of the tested commit, `Beta-X.Y.Z` or `vX.Y.Z`,
  must match the TOC version before the CurseForge job can run. For this beta,
  use `Beta-0.8.8`. GitHub Releases retains its separate token and existing tag
  triggers. Supply release notes in `docs/CHANGELOG-RETAIL.md`.
