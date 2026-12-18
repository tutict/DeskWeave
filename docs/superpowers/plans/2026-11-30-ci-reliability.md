# CI Reliability Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Fix the PID-file race and make CI cover branch pushes, Windows and real integrations.

**Architecture:** Atomically publish the test PID file. Matrix the existing normal jobs and add a separate real-integration workflow with local command parity.

**Tech Stack:** Rust, Python 3.12, pnpm 11.25.0, GitHub Actions, Chromium and Blender.

**Spec:** `docs/superpowers/specs/2026-11-30-ci-reliability-design.md`

## Global Constraints

- Preserve existing worktree changes; do not commit, push or dispatch remotely.
- Keep locked/frozen dependencies, existing assertions and read-only CI permissions.
- Use pinned Linux and Windows images. Do not suppress integration failures.

## Review Focus

- Empty PID file observed before its writer finishes: the reader sees only a complete PID.
- Windows shell/tool setup: all existing checks run and Python is available to Rust tests.
- Feature-branch push: ordinary CI starts without a nonexistent trunk prerequisite.
- Normal CI and weekly integrations overlap: concurrency groups do not cancel each other.
- Real service or executable failure: integrations fail visibly and retain useful diagnostics.

## Task 1: PID publication

**Files:** `apps/desktop/src-tauri/src/process.rs`

- [x] Make the process-tree fixture delay writing to the already-created PID file; run its existing test and observe the empty-file failure.
- [x] Publish a fully written temporary file with rename, preserving all process-tree assertions.
- [x] Run Rust check, format and the full library suite; repeat the Windows regression under normal permissions.

## Task 2: Normal CI coverage

**Files:** `.github/workflows/ci.yml`

- [x] Enable pushes on all branches and keep PR/manual triggers.
- [x] Run Python, frontend and Rust jobs on Linux/Windows with consistent shell setup and platform-specific Tauri dependencies.
- [x] Install Python for the Windows Rust process-tree test.
- [x] Validate the workflow with actionlint and run the mirrored local checks.

## Task 3: Real integrations

**Files:** `.github/workflows/integration.yml`, `scripts/ci_local.py`, `docs/development/getting-started.md`

- [x] Add weekly/manual Linux execution with real Chromium and Blender installed.
- [x] Configure enabled browser, Commons, Blender, full-chain and UI smoke checks with report/screenshot upload even on failure.
- [x] Mirror integration commands locally and document prerequisites, triggers and limits of local evidence.
- [x] Execute real browser, Commons, Blender and full-chain tests; review requirements, standards and implementation independently.
- [x] Execute the real UI smoke and verify the local integration entry point end-to-end.

## Evidence ledger

Baseline: remote `09b3dd5` CI was green; current Windows Python had 833 passes plus 8 MCP passes, frontend 116 passes, and the Rust PID test failed once in eight normal-permission repetitions. User authorization covers local fixes and checks, not Git publication.

Task 1: delayed direct publication failed with `ParseIntError Empty`; atomic
publication passed the full seven-test Rust suite, check/format, and 20/20
normal-permission repetitions. Stress output: `.tmp-ci-repair/pid-stress.log`.

Task 2: `scripts/ci_local.py all` completed with exit 0: Python 841 passed /
17 skipped (16 opt-in real tests and one POSIX-only test), frontend 116 passed,
Rust seven passed, and all installation/build/lint/format/check steps passed.
Output: `.tmp-ci-repair/ci-local.log`.

Task 3: both real-test flags enabled; the workflow's selected pytest command
passed all 17 tests with exit 0. JUnit: `.tmp-ci-integration/junit.xml`.
The local integration entry point and UI smoke initially did not start: its normal-
permission execution was rejected twice because automatic approval review
did not finish before its deadline. No unsafe-action judgment was returned.
The second attempt was the single retry allowed by the tool.

Workflow validation: actionlint 1.7.12, `-shellcheck=` on both workflows,
exit 0. The label allowlist preserves the already-hosted `ubuntu-26.04` image
while accounting for actionlint's older built-in catalog. Shellcheck was not
available on this Windows machine; bash scripts require hosted verification.

Independent review: no actionable defects; Spec, Standards and Implementation
Quality passed. At that point Verification/Evidence was incomplete for real UI
smoke, the local integration entry point, and the new hosted workflows.
Hosted Windows setup, Linux Blender/Chromium installation, triggers and artifact
upload remain unverified because the changes have not been published.

Historical ruling: preserve the current workspace and all unrelated changes; no worktree,
commit or push is needed for this local repair. Publication is outside the
current authorization. Next action: obtain execution approval for
`.venv/Scripts/python.exe scripts/ci_local.py integration`, then verify its two
steps before declaring all local validation complete.

Update after explicit approval: the user replied "我批准" for that exact command.
The command and its single allowed retry still did not start because automatic
permission approval review timed out before process creation. Authorization was
already granted and was not requested again. The user then ran the approved
command in their local terminal, resolving the execution-infrastructure blocker.

Completion evidence, 2026-11-30: user-provided terminal output for
`scripts/ci_local.py integration` reports 17 tests passed in 35.47s, real UI
smoke passed in 20.6s, and `all mirrored CI steps passed`. UI observations:
five candidates and five previews, all five retained after confirmation and
restored after reload, `state survived a reload: yes`, and `UI SMOKE OK`.
These execution results are attributed to the user's run, not an assistant-run
command. Direct artifact inspection confirms JUnit tests=17, failures=0,
errors=0, skipped=0, time=35.470; screenshots generated at 15:50 show the five
candidate previews and a successful `SmokePlane` Blender artifact.

Local implementation and validation are complete. Final actionlint, script
Ruff lint/format and `git diff --check` passed. Independent final review passed
all four local axes: Spec, Standards, Implementation Quality and Verification /
Evidence. New hosted Windows/Linux setup, triggers and artifact
upload remain explicitly unverified until publication. No commit, push or
remote dispatch was performed. The root checkpoint is inactive; no local test
needs to be resumed.
