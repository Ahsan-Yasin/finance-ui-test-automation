# GitHub workflow

## Issues and pull requests

1. Create an issue with the behavior, expected outcome, and affected test data sources. Assign its owner from the [team task breakdown](team-plan.md).
2. Branch from `main` with a short name such as `feature/budget-scenarios`. Make focused commits and link the issue in the pull request body with `Closes #<issue>`.
3. Request the other team member’s review. Include the scenarios run locally and link any relevant Actions report.
4. Update the branch with the latest `main` and confirm the **Merge gate** passed. Resolve review feedback before merging.

## Testing and merging

**Finance test automation** runs on every pull request targeting `main`, on merge-queue checks when a queue is enabled, after pushes to `main` including merges, and on version tags. **Merge gate** fails if the logic suite or any browser matrix job fails.

After review, squash merge through GitHub or run **Merge a reviewed pull request** from the Actions tab with its PR number. The workflow verifies that the PR is open, ready, from this repository, up to date with `main`, free of outstanding change requests, and has a passing merge gate. It matches the tested head SHA when requesting the merge and explicitly dispatches a fresh `main` test run. GitHub suppresses push-triggered runs for changes made with the workflow token. [GitHub token behavior](https://docs.github.com/en/actions/concepts/security/github_token).

If the repository plan offers private branch protection, add a rule for `main` that requires pull requests, one approving review, and **Merge gate**, with branches required to be up to date. This also enforces the same checks for merges done outside the workflow. [Protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches).

## Publish a version

Tag a tested commit on `main` and push the version tag.

```bash
git switch main
git pull --ff-only
git tag -a v1.0.2 -m "Finance UI automation v1.0.2"
git push origin v1.0.2
```

The tag runs the complete test matrix again. On success, the publish job verifies the tag commit belongs to `main` and publishes a GitHub release with the framework ZIP and the standalone Allure HTML report. Collaborators download both assets from Releases.
