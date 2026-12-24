---
name: reviewing-pull-requests
description: >-
  Reviews a pull request or branch diff for three things: security flaws the change introduces,
  leftovers it leaves behind (references to removed or renamed commands and options, code that
  only tests still use, unused imports), and user-facing text that outside readers cannot follow
  (decision history, TODOs, several words for one concept, docs that do not match the code).
  Reports only findings, each with file, line and fix. Use when asked to review a PR, a branch
  against main or master, a diff before merging, or to run the automated review in CI and post
  comments. Not for writing tests, fixing failing tests, writing PR descriptions, refactoring,
  or a full security audit of a whole codebase.
---

# Reviewing pull requests

A review is a list of facts the author can act on: where, what is wrong, what to write instead.
Three areas matter most, because they are what a passing test suite does not catch: security,
leftovers of the old code, and text that outside users read.

## Workflow

Copy this checklist and tick items off:

```
- [ ] 1. Get the diff and the repo after the change; read the project's rules and term list
- [ ] 2. Leftovers: python3 scripts/find_leftovers.py <diff> <repo>, then confirm each candidate
- [ ] 3. Security: trace untrusted input on changed lines (references/security.md)
- [ ] 4. User-facing text: docs, help strings and messages (references/docs.md)
- [ ] 5. Write the findings in the format below; drop anything you could not confirm
```

**1. Get the change.** Locally: `git diff $(git merge-base origin/HEAD HEAD)...HEAD > /tmp/pr.diff`.
For a PR: `gh pr diff N > /tmp/pr.diff`. Read CLAUDE.md, AGENTS.md, CONTRIBUTING.md and any
engineering guide for project rules and a term list; they decide what counts as a finding.

**2. Leftovers.** Run `python3 scripts/find_leftovers.py <diff> <repo>`. It lists references to
removed commands and options, functions this change left unused (or used only by tests), unused
imports in changed files, and options documented but never defined. Open each hit and keep it
only if it is real. Then look for what the script cannot see: prose and help text that still
describes removed behavior, settings keys nothing reads, fixtures and tests for removed features.

**3. Security.** Follow [references/security.md](references/security.md). Report a sink only
when you can name where its input comes from.

**4. User-facing text.** Follow [references/docs.md](references/docs.md). It covers README and
docs, and also the strings in code that users see: `help=`, error messages, printed output.
Check every changed string against the project's term list.

## Findings format

Write the review in this shape and nothing else:

```markdown
## Blocking
- `path/file.py:42` **Security** · The note title from the fetched page goes into `os.system`; a title with `'` runs commands. Run `subprocess.run(["open", path])` without a shell.

## Should fix
- `README.md:8` **Leftover** · Shows `clipnote export --dest`, which the parser no longer has. Replace with `clipnote publish`.

## Nits
- ...
```

- Every finding starts with `file:line` from the repo after the change. Several places with the same problem are separate bullets, one per line, so each can become an inline comment.
- Category is one of **Security**, **Leftover**, **Docs**, **Bug**.
- State the fact and the fix. No praise, no summary of what the PR does, no "consider" without a concrete change.
- Leave a section out when it has no findings. With no findings at all, write `No blocking findings.` and stop.
- Pre-existing problems outside the change go under Nits, marked `(pre-existing)`, and only if they are Security or would mislead a user.

## In CI

When the prompt gives a PR number and the inline-comment tool is allowed, post each finding as
an inline comment on its line (`mcp__github_inline_comment__create_inline_comment`), then post
the whole list once with `gh pr comment N --body-file <file>`. Never approve, request changes
or push commits.

## Gotchas

- **Safe patterns are not findings:** an argument list without a shell, parameterized SQL, a value that only the program itself sets. Reporting them trains authors to ignore the review.
- **Dispatch tables count as uses.** A function in a `COMMANDS = {...}` dict or registered by a decorator is used.
- **Code identifiers keep their names** when the term list says so (`preview` in code, 草稿 in text). Report the user-visible string, not the identifier.
- **A reason for current behavior is a fact.** "Sent once, because resending creates duplicates" stays. "To avoid the duplicate problem we had before, now…" is history: keep only the current fact.
- **Obviously fake test secrets** (`FAKE`, `test`, `example`) are not leaks.
- **Read the code before saying the docs are wrong.** A doc claim is a finding only when the code does something else.
