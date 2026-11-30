# Moving Your API Keys to the macOS Keychain

**A CTM engineering guide**

---

## Why this matters

Most of us keep API keys in a plaintext file — `.txt`, `.env`, a note, a
spreadsheet, a Slack message to ourselves. That's convenient, but it means
every key you own is readable by:

- **Any process running as you** — no permission prompt, no audit trail
- **Backup and sync services** — iCloud, Time Machine, Dropbox all copy that
  file verbatim, forever
- **Anyone with access to your Mac** — the file is usually mode `644`,
  meaning *any user account* can read it
- **Anything you paste into an LLM, ticket, or log** — a stray `cat env.txt`
  puts every credential in your history

The macOS Keychain solves the storage problem with tools you already have.
This guide walks through moving your secrets there, whatever form they're
currently in, and updating your scripts to read from the Keychain instead.

**Time required:** 20–40 minutes, depending on how many scripts you have.

**You will need:** macOS, Terminal, and your existing secrets wherever they
currently live.

---

## What you'll end up with

```
Your scripts  ──>  secrets_helper.py  ──>  macOS Keychain  (service: ctm-env)
                            │
                            └──>  env.defaults   (non-secret config, plaintext)
```

- One Keychain entry per secret, named exactly as you already refer to it
- A tiny helper module your scripts import
- Non-secret values (account IDs, field names) stay in a plaintext file
  because they aren't sensitive and you'll want to read/edit them
- The original plaintext file stays in place until *you* decide to delete it

---

## Part 1 — Understand what you have

Before moving anything, take inventory. Run this in Terminal:

```bash
# Find candidate secret files in your home directory
find ~ -maxdepth 3 \( -name "*.env" -o -name "env.txt" -o -name ".env*" \
  -o -name "*secrets*" -o -name "*credentials*" \) -type f 2>/dev/null

# Check permissions on anything you find (644 = world-readable = bad)
ls -la ~/scripts/env.txt
```

Also think about the non-file places keys hide:

- **Shell config** — `export OPENAI_API_KEY=...` in `~/.zshrc`
- **Password manager exports** — 1Password/Bitwarden CLI dumps
- **Git config** — credentials in `.gitconfig` or `.git-credentials`
- **Tool-specific stores** — `~/.aws/credentials`, `~/.netrc`, `~/.config/gh/hosts.yml`
- **CTM's own files** — `~/.ctm/env`, or per-account `.env` files in project folders

> **Don't delete anything yet.** The original file is your safety net until
> you've verified your scripts work against the Keychain.

---

## Part 2 — Set up the helper

The helper is a single Python file. Grab it from the shared location (or ask
the person who sent you this guide) and place it at `~/scripts/secrets_helper.py`.

Verify it works:

```bash
python3 ~/scripts/secrets_helper.py doctor
```

You should see something like:

```
security CLI:      yes
keychain service:  ctm-env
secrets found:     0
```

Zero secrets is expected — we haven't imported anything yet.

### Install the `setkey` shortcut

`setkey` gives you a one-line way to add or rotate secrets. Save this as
`~/.local/bin/setkey`, then make it executable:

```bash
mkdir -p ~/.local/bin
# ... paste the setkey script here ...
chmod +x ~/.local/bin/setkey
```

Make sure `~/.local/bin` is on your PATH. Add this to `~/.zshrc` if it isn't
already there:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

Then reload your shell: `source ~/.zshrc`

---

## Part 3 — Import your existing secrets

### Option A: automatic import (recommended for most people)

The importer reads your existing files, figures out the format, and shows you
a **masked preview** before writing anything.

```bash
# ALWAYS dry-run first — this writes nothing
python3 ~/scripts/import_secrets.py --dry-run ~/scripts/env.txt
```

You'll see output like:

```
  env.txt  [KEY=VALUE]  24 key(s)
    [SECRET] OPENAI_API_KEY            sk-s...0tQA (167 chars)   credential-shaped name
    [SECRET] twilio_api_clientsecret   jKgZ...43Qj (32 chars)    credential-shaped name
    [config] CTM_ACCOUNT_ID            **                       configuration, not a credential
    [CHECK ] CTM_google                G8r$...9Lq* (16 chars)    unclear -- review manually

  20 secret(s), 3 config value(s), 1 needing review
```

The importer understands these formats automatically:

| Format | Example | Common source |
|---|---|---|
| `KEY=VALUE` | `OPENAI_API_KEY=sk-abc...` | `.env` files |
| `KEY: VALUE` | `ctm_main:YTQ2...` | credential files |
| `KEY VALUE` | `aws_secret_access_key wJalr...` | AWS credentials |
| `export KEY=VALUE` | `export TOKEN=xyz` | shell config |
| JSON | `{"STRIPE_KEY":"sk_live_..."}` | tool configs |

It sorts every key into three buckets:

- **`[SECRET]`** — will be imported (credential-shaped name or long opaque value)
- **`[config]`** — skipped by default (account IDs, field names, URLs)
- **`[CHECK ]`** — needs your eyes (short values, unusual names)

Handle the edge cases interactively:

```bash
python3 ~/scripts/import_secrets.py --interactive ~/scripts/env.txt
```

For each `[CHECK]` and `[config]` key it asks whether to import, rename, or
skip. When you're happy with the plan, run it for real:

```bash
python3 ~/scripts/import_secrets.py ~/scripts/env.txt
```

Import from several files at once:

```bash
python3 ~/scripts/import_secrets.py --dry-run ~/.env ~/.aws/credentials ~/.ctm/env
```

Useful flags:

```bash
--dry-run          preview only, never writes
--prefix CTM_      only import keys starting with CTM_
--skip SOME_KEY    skip a specific key (repeatable)
--service NAME     use a different Keychain service label
--yes              skip the confirmation prompt (for scripts)
--quiet            less output
```

> **If you import into a custom `--service`**, the shared name manifest
> (`~/scripts/env.keys`) is deliberately *not* touched. It only tracks the
> default `ctm-env` service.

### Option B: add secrets one at a time

For new secrets, or when you'd rather not bulk-import:

```bash
setkey OPENAI_API_KEY:sk-abc123...
setkey 'zenoti_token:abc def ghi'      # quote values with spaces
setkey ctm_main:YTQ2Njc4...            # colons inside the value are fine
```

Only the **first** colon separates name from value, so base64 credentials
(which contain colons) import correctly.

Other forms:

```bash
setkey SOME_KEY          # omit the colon → prompts with hidden input
setkey --list            # list stored key names
setkey --delete SOME_KEY # remove from Keychain + manifest
```

> **Hidden input is the safest option.** `setkey SOME_KEY` prompts for the
> value without echoing it, so it never lands in your shell history or the
> process list. Use the `name:value` form only for values you don't mind in
> history.

### Option C: store one secret with plain `security`

No helper needed — this is the underlying command:

```bash
security add-generic-password -s ctm-env -a MY_KEY -w 'the-value' -U
```

The `-U` flag means "update if it exists," so this safely handles rotation.

If you use this directly you must also record the name, or tooling that
enumerates keys won't see it:

```bash
echo MY_KEY >> ~/scripts/env.keys
```

---

## Part 4 — Verify the import

Check that your secrets are readable:

```bash
python3 ~/scripts/secrets_helper.py list
python3 ~/scripts/secrets_helper.py get OPENAI_API_KEY
```

Or with the raw tool:

```bash
security find-generic-password -s ctm-env -a OPENAI_API_KEY -w
```

**Sanity check a value against your original file** before you trust the
import. The `sed` below strips whatever separator your file uses (`:` or `=`):

```bash
diff <(grep '^OPENAI_API_KEY' ~/scripts/env.txt | sed 's/^[^:=]*[:=]//') \
     <(python3 ~/scripts/secrets_helper.py get OPENAI_API_KEY) \
  && echo "match" || echo "MISMATCH - investigate"
```

---

## Part 5 — Point your scripts at the Keychain

### The simple case: a script that reads a file

If your script does something like this:

```python
with open(os.path.expanduser("~/scripts/env.txt")) as f:
    for line in f:
        if line.startswith("CTM_BASIC_AUTH:"):
            token = line.split(":", 1)[1].strip()
```

Replace the file read with the helper:

```python
import sys, os
sys.path.insert(0, os.path.expanduser("~/scripts"))
from secrets_helper import get

token = get("CTM_BASIC_AUTH")
```

The helper checks, in order:

1. `os.environ` — an exported variable still wins, as before
2. macOS Keychain
3. `~/scripts/env.defaults` — non-secret config
4. `~/scripts/env.txt` — **only if it still exists**

Because of step 4, **nothing breaks if you migrate gradually.** Scripts
updated today work; scripts you haven't touched yet keep working off the file.

### If you have many scripts

There's a patcher that injects the bootstrap into every file that reads
`env.txt`. It's non-invasive: it keeps your existing parser and just redirects
the file path.

```bash
# Preview what would change
python3 ~/scripts/patch_env_readers.py

# Apply (creates a .prekcbak backup of each file first)
python3 ~/scripts/patch_env_readers.py --apply
```

It's idempotent — running it twice won't double-patch.

### Available helper functions

```python
from secrets_helper import get, get_required, load_env, list_keys

token  = get("CTM_BASIC_AUTH")            # None if missing
token  = get_required("CTM_BASIC_AUTH")   # raises KeyError with guidance
all_    = load_env()                       # dict of everything
names  = list_keys()                       # list of stored key names
```

---

## Part 6 — Rotate anything that was exposed

**This is the step people skip, and it's the one that matters most.**

Moving a key to the Keychain protects it *going forward*. It does nothing
about the copies that already exist — in backups, sync services, that Slack
message, or the LLM chat where you pasted it. **A key that was ever in a
plaintext file should be considered compromised.**

Work through your list and rotate:

| Key type | Where to rotate |
|---|---|
| OpenAI / Anthropic / xAI | Provider dashboard → API keys → revoke old, create new |
| GitHub PAT | github.com → Settings → Developer settings → Personal access tokens |
| Twilio | Console → Account → API keys |
| CTM | CTM app → Account settings → API access |
| Google | Google Cloud Console → Credentials |
| Database passwords | Whatever manages the DB |

After rotating, update the Keychain with the same command — it overwrites:

```bash
setkey OPENAI_API_KEY:sk-new-value-here
```

**Priority order** — rotate the ones with the most blast radius first:

1. Anything that can spend money (LLM providers, Twilio)
2. Anything that can touch source code or production (GitHub PAT, cloud creds)
3. Everything else

> **Tip:** delete any message, note, or ticket where you pasted a key. When
> you paste one into an LLM to debug something, treat it as burned and rotate
> it afterward.

---

## Part 7 — Delete the plaintext source

Once you've verified your scripts work and rotated exposed keys:

```bash
rm -P ~/scripts/env.txt
```

`-P` overwrites the file before unlinking (best-effort; meaningless on SSDs
due to wear-levelling, but it's the right habit).

**Before you delete, confirm:**

- [ ] `python3 ~/scripts/secrets_helper.py doctor` finds all your keys
- [ ] Your most-used scripts run successfully
- [ ] You've rotated anything sensitive that was in the file
- [ ] You have a backup of the *non-secret* config values (they stay in `env.defaults`)

**Don't** re-run `import_secrets.py` or the old migrator against the file
after rotating keys — you'd overwrite your new Keychain entries with the old
revoked values.

---

## Everyday usage

```bash
# Add or rotate a secret
setkey NEW_KEY:value
setkey NEW_KEY                      # hidden prompt (recommended)

# Read a secret
python3 ~/scripts/secrets_helper.py get NEW_KEY
security find-generic-password -s ctm-env -a NEW_KEY -w

# List what's stored
setkey --list
python3 ~/scripts/secrets_helper.py list

# Health check
python3 ~/scripts/secrets_helper.py doctor

# Bulk export (for piping into another tool)
python3 ~/scripts/secrets_helper.py export --format dotenv
```

### Running a script that expects environment variables

If a tool only reads environment variables and won't take a file:

```bash
env $(python3 ~/scripts/secrets_helper.py export --format dotenv) your-command
```

---

## How secure is this, really?

**What the Keychain protects against:**

- Other user accounts on the Mac — entries are per-user, encrypted at rest
- Backup/sync services — the Keychain is encrypted, and it's not a file you
  accidentally commit to git
- Accidental exposure — no `cat env.txt`, no grep-able plaintext on disk

**What it does *not* protect against:**

- **Malware running as you.** The Keychain unlocks for your login session, so
  a process running as your user can read entries — though the first access
  from a new program triggers a permission prompt.
- **A compromised Mac.** Full disk access means full Keychain access.
- **Bad habits.** If you paste keys into chat or commit them, the Keychain
  doesn't help.

**Treat it as:** a large, meaningful improvement over plaintext files, not
cryptographic armour against a compromised machine. For higher-value
credentials, a proper secrets manager (1Password CLI, Vault, AWS Secrets
Manager) is the next step up — and the `secrets_helper.py` design lets you
swap the backend later without touching your scripts.

---

## Sharing secrets with teammates

**Never** send credentials over Slack, email, or tickets. Options:

- **1Password / Bitwarden shared vault** — the standard answer
- **Keychain with iCloud Keychain sharing** — works for small teams
- **`security` export/import between machines** — requires a shared password;
  see `security export -h`

When onboarding someone, share *how to retrieve* a secret from the shared
vault, not the secret itself.

---

## Troubleshooting

**`security: SecKeychainSearchCopyNext: The specified item could not be found`**
The key isn't stored, or the name is misspelled. Check with
`setkey --list`.

**A script still reads the old file**
Check whether it hardcodes the path. Search for it:

```bash
grep -rn "env.txt" ~/scripts --include=*.py --include=*.sh --include=*.mjs
```

**A GUI app asks "X wants to use your confidential information"**
Expected on first read by a new program. Click **Always Allow** for tools you
trust; investigate anything unexpected.

**Values with special characters come out wrong**
Quote them when using the inline form: `setkey 'KEY:val$ue!'`. Better: use
`setkey KEY` and paste at the hidden prompt.

**I imported a config value I didn't mean to**

```bash
setkey --delete THAT_KEY
```

**I need to roll back to the file entirely**
If your scripts were patched, they honour a legacy switch:

```bash
CTM_SECRETS_LEGACY=1 python3 your_script.py
```

Or restore the pre-patch originals:

```bash
cd ~/scripts
while IFS= read -r b; do cp -p "$b" "${b%.prekcbak}"; done \
  < <(find ~/scripts -name "*.prekcbak" | grep -vE '\.venv|site-packages|/venv/')
```

---

## Quick reference

| Task | Command |
|---|---|
| Add/rotate a secret | `setkey KEY:value` |
| Add with hidden prompt | `setkey KEY` |
| List key names | `setkey --list` |
| Remove a key | `setkey --delete KEY` |
| Read a value | `security find-generic-password -s ctm-env -a KEY -w` |
| Preview an import | `python3 ~/scripts/import_secrets.py --dry-run FILE` |
| Run an import | `python3 ~/scripts/import_secrets.py FILE` |
| Health check | `python3 ~/scripts/secrets_helper.py doctor` |
| Patch scripts | `python3 ~/scripts/patch_env_readers.py --apply` |
| Find leftover file readers | `grep -rn "env.txt" ~/scripts` |

---

## Questions

Ask in **#ctm-engineering** (or whoever shared this guide). If you hit a
format the importer doesn't recognise, share the *structure* — never the
values — and we'll add support.

**The one rule:** if a secret was ever in a plaintext file, on a shared
drive, or in a chat, rotate it. Storage is the easy part.