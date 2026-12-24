# Pull request review

Every pull request to this repository gets an automated review from Claude. The review covers
security flaws the change introduces, leftovers of removed code, and user-facing text: decision
history, several words for one concept, and docs that do not match the code.

| Part | Path |
|---|---|
| Workflow | `.github/workflows/claude-review.yml` |
| Review instructions | `.claude/skills/reviewing-pull-requests/` |
| Source of the instructions | the `reviewing-pull-requests` skill in the agent-skill repository, with its evals |

## When it runs

The workflow runs when a pull request is opened, gets new commits, is reopened or leaves draft.
Drafts and pull requests from forks are skipped, and only people with write access trigger it.
It posts one inline comment per finding and one summary comment. It never approves, requests
changes or pushes commits.

The action reads `.claude/` from the base branch, so a pull request cannot change the review
instructions it is reviewed with. A change to the skill takes effect after it is merged.

## Setup

The workflow authenticates with a Claude subscription token stored as the repository secret
`CLAUDE_CODE_OAUTH_TOKEN`:

    claude setup-token
    gh secret set CLAUDE_CODE_OAUTH_TOKEN

Install the Claude GitHub App on the repository (`/install-github-app` in Claude Code) so the
review can post comments. Reviews use the subscription's usage limits.

## Run the same review locally

    gh pr diff 1 > /tmp/pr.diff
    python3 .claude/skills/reviewing-pull-requests/scripts/find_leftovers.py /tmp/pr.diff .
    claude -p "/reviewing-pull-requests Review pull request 1. The diff is in /tmp/pr.diff."

## Update the instructions

Change the skill in the agent-skill repository, run its evals, then copy `SKILL.md`,
`references/` and `scripts/` into `.claude/skills/reviewing-pull-requests/`.
