# BB-Sim | Codex handoff · 27 December 2026

**Cal has more instructions to give before implementation.** Read his current request first. If he is only setting up the workspace, wait for that brief. The design questionnaire is finished. Design approval does not authorise merging either pull request.

## What is in this checkout

- Local branch `codex-design-handoff` starts from `voting-history-grid` at `3019094`, which includes main at `c8f6081`. It keeps the voting history grid. This handoff adds only documentation.
- [Planning PR #1](https://github.com/CallumMero/bb-sim/pull/1) at `1b9f6fa` supplied the three documents below. The approved specification describes the intended behaviour. The code here still uses the previous generator.
- [Implementation PR #2](https://github.com/CallumMero/bb-sim/pull/2) at `dc93cae` is a **paused experiment**, separate from this checkout. It was started before Cal gave the next brief. Do not treat it as the baseline. The author may want to reuse parts later. Both PRs were open at handoff.

## Read in this order

1. [Approved attribute redesign](docs/attribute-generation-decisions.md) governs generation. All 18 scores start as independent normal draws with mean 50 and SD 20. Evaluate all 20 relationships once. Cascade across groups, freeze cyclic inputs, rank incoming changes by absolute size with weights 1, ½, ¼ and so on, round and hard-cap to 1–100. Intelligence’s four physical effects use zero or −0.30 to −0.10. Preserve the age effect. No anchors, group restrictions, preset archetype ranges or cast quotas. Assign the two descriptive labels last. Labels have no influence on gameplay.
2. [Critical simulation plan](docs/critical-simulation-plan.md) covers the separate gameplay audit. The high-awareness multiplier can cancel during normalisation. Controlled first-nominee odds were 66.67% at both 65 and 100 awareness with a −80 strategic assessment against one neutral target. The alternative multiplier formula is a proposal. Shared threat heat is intentional. Keep these changes separate from generation.
3. [Completion checklist](docs/product-completion-checklist.md), [current state](docs/current-state.md) and [release scope](docs/release-scope.md) anchor the remaining work. The old roadmap is historical. Preserve stable task IDs and evidence requirements.

## Evidence from the paused experiment

These figures apply only to PR #2. The [hosted checks](https://github.com/CallumMero/bb-sim/actions/runs/52145517678) passed. An earlier local run found 12 alliance events over four seeds. The timing test sample grew to twelve seeds with the original threshold. Review alliance frequency separately. Do not infer balance from a green test.

The 100,000-profile sample (seed 270126) reached all 20 rules. Ratings of exactly 1 or 100 rose from 1.44% to 2.26% after correlations. Deceptiveness reached 4.71%. Moderate physical coefficients reduced physical endpoint rates from 2.30% to 1.94% against the stronger alternative. These are observations, not targets. The prototype’s label scoring and tie handling are engineering choices open to review.

## Working practice

Use [development workflow](docs/development-workflow.md), [setup](docs/development.md) and [issue tracking](docs/agents/issue-tracker.md). Check branch and status before editing. Keep unrelated work and saves intact. Use separate branches or worktrees for concurrent changes. Work from the brief Cal gives you, identify overlaps before combining changes, and report evidence plus remaining limitations. Never merge into main without Cal’s approval.
