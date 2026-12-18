# CI reliability

The user authorized fixing the three findings from the CI inspection: the
Windows PID-file race, missing push checks on the current default branch, and
missing Windows and real-integration coverage.

## Approach

Keep the existing Rust process-tree assertion and publish its PID file only
after the writer closes it. Add a deliberate delay before writing so the same
test consistently detects publication before readiness.

Run the existing Python, frontend and Rust checks on both `ubuntu-26.04` and
`windows-2025`, on every branch push and pull request. Use a separate weekly and
manually dispatched integration workflow for real Chromium, Wikimedia, Blender
and the UI-to-runtime chain. Separating external services keeps their failures
visible without making normal PR checks depend on third parties.

Increasing sleeps would leave the PID race intact. Creating or renaming a trunk
branch would change repository organization unnecessarily. Putting network tests
on every push would add external availability and installation cost to each PR.

## Constraints and acceptance

- Preserve existing worktree changes. No commits, pushes or remote dispatches are
  authorized by this task.
- Keep Python 3.12, pnpm 11.25.0, frozen/locked dependency installation and
  read-only workflow permissions.
- All six normal platform jobs must retain their existing checks.
- The Windows Rust job must install Python so the process-tree test runs.
- Real tests must be enabled explicitly and report real failures; do not add
  `continue-on-error`, blanket retries or substitute mocked success.
- Validate workflow syntax, repeat the Windows regression, run the local normal
  suites and real integration checks available on this machine. Report hosted
  runner execution separately from local evidence.

## Delivery mode

LoopPilot Lightweight: one implementation owner, ordinary code reversion, no
runtime API or authorization changes. Review requirements, conventions, code
quality and observed verification independently before delivery.
