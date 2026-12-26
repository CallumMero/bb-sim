# Development Workflow

The current workflow is in [development setup and quality gate](development.md). It replaces the older renovation-era install instructions. Use the declared versions and committed locks; keep Windows and WSL dependencies in separate checkouts.

Track work through the [completion checklist](product-completion-checklist.md), [local issue conventions](agents/issue-tracker.md) and dated evidence under `docs/baselines/`. The [release scope](release-scope.md) controls which features belong in the first release.

## Branches

`main` is the core project and should always work. Nothing is committed straight to it.

1. Start each update from an up-to-date `main` on its own branch, named for what it does, such as `voting-history-grid`.
2. Push the branch and wait for all three GitHub checks to pass.
3. Merge it once Cal has approved it, as one squashed commit.
4. Delete the branch, then bring local copies of `main` up to date.
