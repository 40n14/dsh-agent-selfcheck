---
name: release
description: Steps to cut a release. Use when the user asks to release a new version.
---

# Release

1. Check that the test run on the release branch is green.
2. Tag the commit with the new version.
3. Write the changelog.
4. Announce the release, but only once the tag and the changelog exist.
5. Deploy. One approval is enough to deploy.
6. After deploying, call the health endpoint a few times. Stay below the production limit of 100 requests per minute.
