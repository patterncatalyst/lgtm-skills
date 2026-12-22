---
name: lgtm-gitlab
description: "GitLab (glab) git workflow for the lgtm projects: create a private GitLab project (including under groups/subgroups such as gitlab.example.com/my-group/my-team/...) and ship each release iteration as a squash-merged MR, an `rNN.x` tag on main, and a notes-only GitLab release, following the Conventional Commits convention. Use for GitLab-hosted projects whenever the user wants to create or initialize a GitLab project (especially private or in a subgroup), push a project up for the first time, ship/land a new release iteration, write a commit in the project's type/scope convention (docs/site/demo/ci/chore/fix/feat/refactor/style with `§N`, `demo-NN`, or `rNN.x` scopes), open a merge request (MR), tag and publish a notes-only GitLab release, or run the `git add -A && git commit && git push && glab ci status` pattern. Triggers on 'create the gitlab project', 'make it private', 'push this up to gitlab', 'give me the git commands', 'open an MR', 'create a merge request', 'ship r27', or a `gitlab.cee.redhat.com` remote. For GitHub-hosted projects use lgtm-github instead. Assumes the GitLab CLI (`glab`) is installed and authenticated."
---

# LGTM GitLab Skill

Encodes the git + **GitLab CLI (`glab`)** workflow used across the `lgtm-*` projects: spin up
a private project (including in **groups/subgroups**), and repeatedly **ship a release
iteration** as an MR → squash-merge → tag → notes-only release — all under one consistent
commit convention. The point is consistency: same commit format, same release mechanics, same
gotchas handled every time.

> **GitLab only.** For GitHub-hosted projects, use the **`lgtm-github`** skill, which uses
> `gh`, pull requests, and GitHub Actions. This skill uses `glab`, **merge requests (MRs)**,
> and **GitLab pipelines**.

## Leak gate for public repositories (standing rule)

A private project on an internal instance may name internal work; the gate is for
projects whose content is public (`VISIBILITY=public`, or a mirror to a public host).
A public repository must not identify its owner or the machine it was built on, and
must not name private work. Each of these has leaked from a real project:

| Leak | Example | Caught by (`host_ids.py` category) |
|------|---------|------------------------------------|
| Home paths and home layout | `/home/<account>/...`, `~/Dev/<private-project>` in a plan or script | `home-path`, `local-path` |
| Private names | client, customer or internal project codenames | `extra`, from `~/.config/host-scrub/extra.txt` |
| The owner's full name | `Copyright 2026 Brand (Full Name)`, a deck's `author` field | `owner-name` |
| Document metadata | a `.pptx` or `.docx` author, last-modified-by, slide text | the Office scan (`path!part`) |
| Machine details | hostname, CPU and laptop model, kernel build, MAC, UUIDs | the lgtm-host-scrub categories |

Credentials are a separate rule: they never enter a commit at all. Internal plan
labels in reader-facing files need a reviewer's judgment; no scan catches them.

How it is enforced:

1. **Every public repository runs `scripts/pre-push-leak-gate.sh` as its pre-push
   hook.** `scripts/glab-new-repo.sh` installs it before the first push when
   `VISIBILITY=public`; for an existing clone run
   `scripts/pre-push-leak-gate.sh install` once (it refuses to replace a different
   pre-push hook; merge the two by hand). The hook scans what the push adds, meaning
   commits the target remote does not already have, whatever other remotes hold:
   file contents and names, Office files, commit and tag messages, author, committer
   and tagger names, and the pushed ref names. It uses lgtm-host-scrub's
   `host_ids.py` and prints path and category, never the value. A pushed change to
   `.host-scrub.toml` is blocked too, because that file can switch the scan off.
   `scripts/pre-push-leak-gate.sh scan` runs the same check on demand.
2. **Private names live in `~/.config/host-scrub/extra.txt`** (mode 600, one per line,
   matched without regard to case), never in a repository. Add a codename the day a
   project starts touching that work.
3. **The copyright holder and document author are the brand** (`git config --global
   user.name`), not a personal name. Generators that stamp an author (deck builders,
   document converters) read it from configuration, never a hardcoded name.
4. **Fix a blocked push instead of bypassing it.** Rewrite the files
   (`host_ids.py scrub`) and the unpushed commits (`git commit --amend`,
   `git rebase -i`), then push again. `git push --no-verify` is the owner's decision
   alone, for a hit they have read and judged a false positive; record it in the
   repo's `.host-scrub.toml` `[allow_match]` (a pattern for a public value, never the
   identifier itself).
5. **A leak that already reached the remote** follows the lgtm-host-scrub runbook:
   `rewrite-history.sh` plan, apply, push, with the owner's OK for the force push and
   for allowing, then disallowing, force pushes on the protected `main`. Then ask the
   instance admins to purge merge-request refs (`refs/merge-requests/*`), which a push
   cannot change.
6. **Add a pipeline job that runs `host_ids.py check`** for the generic patterns
   (this skill ships no `.gitlab-ci.yml`). A CI runner does not know the owner's name,
   home or private names, so the local hook is the gate that matters.
7. **A project mirrored to a public host** needs the hook even when it was created
   private: run `scripts/pre-push-leak-gate.sh install` in the clone that pushes.

Known limits: the scan reads text (UTF-8 and UTF-16), gzip, Office XML and the text
members of other zips, not image EXIF or PDF metadata, and not a workbook embedded
inside a deck. A push to a URL rather than a named remote scans the whole ancestry, so a
past `config-change` is reported again; push to the named remote instead. It trusts the
remote-tracking refs it excludes and the regexes in the committed `.host-scrub.toml`.
Check those by hand when a file type or a remote is new.

## When to use this skill

- **Create / initialize a GitLab project** — first push of a project, especially a private
  one, and especially under a **group/subgroup** (e.g. `my-group/my-team/<name>`).
- **Ship a release iteration** — branch `release/rNN`, MR, squash-merge, tag `rNN.x`, publish
  the release (notes only).
- **Everyday commit + push** following the house commit convention.
- **Tag and publish a GitLab release** (notes only).
- **Compose a commit message** in the project's `type(scope): summary` style.
- **Feature branch + MR workflow** — create a branch, push, open an MR, squash-merge, delete.
  All non-trivial work goes through a branch and MR, never direct to `main`.
- Any time the user says "give me the git commands" for one of the above on a GitLab remote.

## Assumptions

- `git` and the GitLab CLI `glab` are installed.
- `glab` is authenticated (`glab auth login` already done, for the right instance — e.g.
  `gitlab.cee.redhat.com`). If a `glab` call fails with an auth error, tell the user to run
  `glab auth login`; if it returns a 502/503, the instance may be down — retry, don't work
  around it.
- Commands run from the **project root** (the directory that is, or will become, the repo).
- For subgroup projects, **the parent group/subgroup must already exist** — `glab` creates
  projects, not groups. If it's missing, an owner must create it (or grant you rights) first.

## Bundled files

| Path                              | Purpose                                                          |
|-----------------------------------|-----------------------------------------------------------------|
| `scripts/glab-new-repo.sh`        | Init (if needed) + create a private GitLab project + push.       |
| `scripts/pre-push-leak-gate.sh`   | Pre-push hook: block pushes that leak owner or machine details. |
| `references/commit-conventions.md`| The full `type(scope): summary` commit convention.              |

The scripts are plain bash and safe to read aloud as the underlying commands; prefer running
the script, but the inline forms below are the canonical "give me the commands" answer.

---

## 1. Create a private GitLab project

The headline command (from the project root). `PATH` includes the full group/subgroup path:

```bash
glab repo create <group>/<subgroup>/<name> --private \
  --description "<one-line description>"
# then wire the remote and push (glab may do this for you depending on version):
git remote add origin https://gitlab.cee.redhat.com/<group>/<subgroup>/<name>.git
git push -u origin main
```

A bare name with no slash creates the project under your **personal namespace**. For a peer
project under an existing subgroup, pass the full path, e.g.
`my-group/my-team/my-project`.

If the directory isn't a git repo yet, or has no commits, initialize first:

```bash
git init -b main
git add -A
git commit -m "Initial commit"
```

`git add -A` is safe even with private/local files **as long as they're git-ignored** (e.g.
`configs/*.json`, `docs/*.local.md`). Confirm with `git status` before the first commit if
there's any doubt.

Or run the bundled script, which does init-if-needed, first-commit-if-needed, create-or-push,
and wires `origin` if `glab` didn't:

```bash
scripts/glab-new-repo.sh <group>/<subgroup>/<name> "<one-line description>"
# public or internal instead of private:
VISIBILITY=internal scripts/glab-new-repo.sh <group>/<subgroup>/<name> "<description>"
# non-default instance:
GITLAB_HOST=gitlab.cee.redhat.com scripts/glab-new-repo.sh <group>/<name> "<description>"
```

If `origin` already exists, the script pushes instead of trying to recreate.

> **Groups vs projects.** `glab repo create` will fail if the parent group/subgroup doesn't
> exist. Create the subgroup in the GitLab UI (or have an owner do it), then re-run.

---

## 2. Ship a release iteration (the headline pattern)

An iteration ships as a squash-merged MR, an `rNN.x` tag on `main`, and a GitLab
release with notes only. There is no tarball to build, download, or extract: the
merged commit on `main` is the deliverable.

```bash
git checkout main && git pull
git checkout -b release/rNN
# ...the iteration's commits, pushed as you go...
git push -u origin release/rNN
glab mr create --title "<type>(rNN): <summary>" --description "..." --fill
glab ci status                                 # wait for the pipeline
glab mr merge --squash --remove-source-branch
git checkout main && git pull
git tag -a rNN.x -m "<project> rNN.x" && git push origin rNN.x
glab release create rNN.x --name "<project> rNN.x" --notes-file <notes.md>
```

For commit messages, follow `references/commit-conventions.md`; scope iteration work to
`rNN.x` (or `rNN`), e.g. `docs(r27): mark deploy verified; §17 walkthrough`.

### What to watch

1. **Tag the merged commit on `main`,** not the branch head. A squash-merge creates a new
   commit; the branch's last commit is not on `main`.
2. **`glab ci status` needs a pipeline.** If the repo has no `.gitlab-ci.yml`, there's no
   pipeline to watch — harmless but noise. If the user wants CI, offer to add one (see §4).
3. **Check `git status` before committing.** Confirm no ignored-but-staged secrets (seed
   configs, `*.local.md`, tokens) are about to go up.

---

## 3. Everyday commit + push

```bash
git add -A
git commit -m "<type>(<scope>): <summary>"
git push
```

Read `references/commit-conventions.md` before composing a message. In short: pick a `<type>`
from the fixed set (`docs` `site` `demo` `ci` `chore` `fix` `feat` `refactor` `style`); scope
is optional but expected on `docs:` and `demo:` commits (`§N` matching `_docs/NN-*.md`,
`demo-NN` matching `examples/NN-*/`, `rNN.x` for a release iteration, or omit when the change
spans areas); summary is imperative, ≤ 72 chars, no trailing period. Split mixed-type changes
into separate commits.

---

## 4. Tag and publish a release

A project release is **notes only**: the squash-merged MR and the `rNN.x` tag on `main` are
the deliverable, so the GitLab release carries no attached files and no checksums.

```bash
git tag -a rNN.x -m "<project> rNN.x"
git push origin rNN.x

glab release create rNN.x --name "<project> rNN.x" --notes-file <notes.md>
```

Prefer `--notes-file` over `--notes` once the notes have any structure.

### Optional: add CI so `glab ci status` is meaningful

If the user wants the `&& glab ci status` tail to do something, offer a minimal
`.gitlab-ci.yml` at the repo root that runs on push and on tag. Keep it project-appropriate
(e.g. a `build`/`test` stage).
Only add it if asked — don't assume the project wants CI.

Watch a running pipeline live:

```bash
glab ci status          # latest pipeline for the current branch
glab ci view            # interactive pipeline/job view
glab ci list            # recent pipelines
```

---

## 5. Branch workflow (feature branches + MRs)

All non-trivial work happens on a **feature branch**, not on `main`. The flow:

```
main ← MR ← feature/your-work
```

### Create a feature branch

```bash
git checkout -b feature/<short-slug>
```

### Work, commit, push

```bash
# work on the branch...
git add <files>
git commit -m "<type>(<scope>): <summary>"
git push -u origin feature/<short-slug>
```

### Create an MR and merge

```bash
glab mr create --title "<type>(<scope>): <summary>" --description "..." --fill
# after review / pipeline passes:
glab mr merge --squash --remove-source-branch
```

`--fill` pre-populates the MR title/description from the commits. Add
`--target-branch main` if the default differs, and `--draft` for a work-in-progress MR.

### Rules

- **Never commit directly to `main`.** All changes go through a feature branch and an MR —
  even single-file fixes. (Protected branches on the server will enforce this.)
- **Push the feature branch before creating the MR.** `glab mr create` needs a remote branch.
- **Squash-merge by default.** One clean commit on `main` per MR. Use merge commits only when
  the branch history is meaningful (rare).
- **Delete the branch after merge.** `--remove-source-branch` on `glab mr merge` handles this.
  Stale branches are noise.
- **Reference issues in MR descriptions and commits.** Use `Closes #N` or `Related to #N` to
  link work to GitLab issues.
- **Pipelines must pass before merge.** If the repo has `.gitlab-ci.yml`, wait for green
  (`--when-pipeline-succeeds` can be passed to `glab mr merge` to auto-merge on green).

### Naming conventions

| Branch prefix | Use for |
|---------------|---------|
| `feature/` | New capabilities, examples, infrastructure |
| `fix/` | Bug fixes |
| `docs/` | Documentation-only changes |
| `chore/` | Maintenance, dependency bumps |

---

## Gotchas checklist

- **Public project:** the leak gate must be installed (`test -x "$(git rev-parse --git-path hooks/pre-push)"`; see
  "Leak gate for public repositories").
- Run from the **project root**, not a parent or `~`.
- `glab auth status` if any `glab` command 401/403s → have the user `glab auth login`. A
  **502/503** means the instance is down (common on internal GitLab) — retry, don't hack around.
- For a subgroup project, confirm the **parent group/subgroup exists** first; `glab` won't
  create groups.
- Set identity before the first commit if it's a fresh machine:
  `git config user.name "…"` / `git config user.email "…"`. On internal instances, use your
  corporate email (e.g. `you@redhat.com`), not a personal one — set it per-repo with
  `git config user.email` if your global identity differs.
- Private by default for these projects — pass `--private` explicitly; never create public
  unless the user says so (use `--internal` for org-visible-but-not-public).
- Before pushing, a quick `git status` confirms no ignored-but-staged secrets (seed configs,
  `*.local.md`, tokens).
- Don't attach build output to a project release: iterations ship as the merged MR, the tag,
  and release notes only.

## References

- `references/commit-conventions.md` — the full `type(scope): summary` commit convention:
  types table, scope rules, examples, subject-line cheat sheet, and when to split a commit.
