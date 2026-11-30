# Adding a skill

Conventions for contributing to this monorepo.

---

## 1. Layout

```
skills/<skill-name>/
├── SKILL.md          # required
├── LICENSE           # required if vendored from another repo
├── README.md         # recommended: human-facing how-to
├── reference/        # optional: deep-dive docs loaded on demand
├── reference.md      # optional: single-file deep dive
└── scripts/          # optional: helper scripts
```

Name the directory after the `name:` in front matter. Use `ctm-` prefix for anything
CTM-specific, and a verb-first suffix that describes the task (`-triage`, `-release`,
`-provisioning`).

---

## 2. `SKILL.md` front matter

```yaml
---
name: ctm-something
description: "Use when <the situation the user is in>. Triggers: <verbatim phrases a user would say>."
---
```

Two hard rules learned the hard way:

1. **`description` must stay under ~1000 characters.** An over-long description fails
   installation with `Invalid SKILL.md: missing required fields (name, description)` even
   though both fields parse correctly. The ceiling is between 1000 and 1030 characters.
   Keep it well under — target 700–900.
2. **Lead with the trigger, not the capability.** The model selects on the situation.
   `Use when ...` beats `This skill does ...`.

### Body shape that works

```markdown
# <Title>

<One paragraph: what this is, what it produces.>

## When to use / when not to
## Required credentials        (link docs/SECRETS-POLICY.md)
## Inputs you need
## Procedure                   (numbered, with commands)
## Evidence to check            (what proves the diagnosis)
## Failure modes               (symptom -> cause -> fix)
## Safety notes                (anything destructive or irreversible)
```

Keep `SKILL.md` focused. Push tables of field definitions, API schemas, and long
troubleshooting trees into `reference/` files and point at them — the body is loaded on
every match.

---

## 3. Credentials

Follow [`../docs/SECRETS-POLICY.md`](../docs/SECRETS-POLICY.md) without exception:

- Read the CTM credential from the Keychain at runtime
  (`service=ctm-env`, `account=ctm_<ACCOUNT_ID>`).
- Never accept a key as a CLI argument, never write it to a plan/report/log.
- Document the expected Keychain entry name in both `SKILL.md` and `README.md`.
- Support `CTM_KEYCHAIN_SERVICE` for test accounts.

A skill that needs a *different* credential shape (OAuth, Twilio SID + token) documents
its own entry names in a table, but stores nothing in the repo.

---

## 4. Scripts

- **Python 3.8+, stdlib only** where possible — no `pip install` step. Add a requirements
  file only if truly unavoidable and call it out in the README.
- Every script that writes files takes an explicit output path, and defaults to a
  gitignored directory (`runs/`, `out/`).
- Every destructive script ships a `--dry-run` that is the default or is loudly
  recommended, plus `--yes` for non-interactive use.
- Progress output goes to **stderr** so `--json` on stdout stays machine-readable.
- Cap unbounded pagination (`max_pages`) — CTM accounts can hold thousands of numbers and
  an uncapped page loop will hang the CLI for minutes.

---

## 5. Before opening a PR

```bash
./scripts/scan-secrets.sh     # must pass
./scripts/install.sh          # must install cleanly
```

Checklist:

- [ ] `SKILL.md` has `name` and `description`, description < 1000 chars.
- [ ] Name in front matter matches the directory name.
- [ ] No credentials, customer data, real account ids, or transcripts committed.
      Example account ids are clearly fake (`123456`).
- [ ] `LICENSE` present if the skill was vendored from another repo, and the origin is
      recorded in the README.
- [ ] README states what the skill does, its inputs, its outputs, and whether it makes
      destructive changes.
- [ ] Any script with write access to a customer account is flagged **Destructive** in
      the skill body.

---

## 6. Vendoring an external skill

Copy the source tree excluding `.git/`, `node_modules/`, and any local config. Keep the
upstream `LICENSE` and `README.md`. Add a provenance note:

```markdown
> Vendored from https://github.com/<org>/<repo> at <commit or date>.
> Local changes: <none | list>
```

Record it in the README table so upstream updates can be diffed rather than re-guessed.
