# Secrets Policy — storing and using a customer's API key

**Required reading before running any skill in this repo.**

Every skill here talks to a live CTM account. Releasing numbers, provisioning inventory,
and reading a customer's call transcripts are real production changes against real
customer data. That work needs a customer credential. This document is the one rule set
for how that credential is stored, read, logged, and retired.

If a step below conflicts with convenience, convenience loses.

---

## 1. The one rule

> **A customer key never lives in a file, a chat, a ticket, or a log.**
> It lives in the macOS Keychain, and it is read at runtime and held only in memory.

Everything else in this document is a consequence of that sentence.

---

## 2. How CTM credentials are stored

All skills use the **same** convention, so one credential format serves all of them:

| Field | Value |
|---|---|
| Keychain service | `ctm-env` (override with `CTM_KEYCHAIN_SERVICE`) |
| Keychain account | `ctm_<ACCOUNT_ID>` — e.g. `ctm_123456` |
| Value | the account's **base64 Basic-auth blob**, exactly as CTM shows it under *Account settings → API access* |

Store it with the hidden prompt so the value never enters shell history:

```bash
# Prompts "password data for new item:" — paste the blob there.
security add-generic-password -s ctm-env -a ctm_123456 -U
```

`-U` means *update if it exists*, so the same command rotates a key safely.

### Why a hidden prompt and not `-w "<key>"`

Passing a value with `-w` puts it in:

- your shell history (`~/.zsh_history`)
- the process list (`ps`) while the command runs
- any shell-session recorder or terminal scrollback

Use `-w` only for throwaway test accounts, never for a customer.

### Verify without printing

```bash
# Confirms the item exists and is readable; does NOT print the value.
# Mac OS may prompt "security wants to use your confidential information" —
# click Always Allow for the Keychain only if you trust this terminal.
security find-generic-password -s ctm-env -a ctm_123456 >/dev/null && echo present || echo missing
```

Show a length and the first 2 characters at most when you genuinely need to confirm
*which* key is loaded:

```bash
security find-generic-password -s ctm-env -a ctm_123456 -w | awk '{print length($0) " chars"}'
```

Never add `-w` to a command you are about to paste into a ticket, Slack, or a chat.

---

## 3. How skills should read it

Pattern the scripts in this repo already follow:

```python
import subprocess, os

KEYCHAIN_SERVICE = os.environ.get("CTM_KEYCHAIN_SERVICE", "ctm-env")

def get_ctm_credential(account_id):
    """Return the Basic-auth blob, or None. Never print the value."""
    try:
        out = subprocess.run(
            ["security", "find-generic-password",
             "-s", KEYCHAIN_SERVICE, "-a", "ctm_%s" % account_id, "-w"],
            capture_output=True, text=True, check=True,
        )
        return (out.stdout.strip() or None)
    except subprocess.CalledProcessError:
        return None          # missing entry — surface as a normal, actionable error
```

Rules for new scripts:

1. **Read at runtime.** Never accept a key on the command line, in a query string, or
   via a positional argument.
2. **Hold in memory only.** No temp file, no cache, no `~/.config` copy.
3. **Pass it as a header, not a URL.** `Authorization: Basic <blob>` — never
   `?api_key=`. URLs land in proxy logs, browser history, and APM traces.
4. **Fail closed.** If the lookup misses, stop with a message naming the expected entry
   (`service 'ctm-env', account 'ctm_<id>'`) — do not fall back to reading a file.
5. **Never echo.** No `print(key)`, no `--verbose` dump of the request, no exception
   handler that formats the header dict.

If your tool must spawn a subprocess that only reads environment variables, scope the
variable to that one command:

```bash
CTM_BASIC_AUTH="$(security find-generic-password -s ctm-env -a ctm_123456 -w)" \
  your-command
```

That is still a shell expansion; prefer a script that reads the Keychain itself.

---

## 4. What never happens with a customer key

| Prohibited | Because |
|---|---|
| Committing it, or any `.env` / `tokens.json` / `config.env` | GitHub is permanent and indexed. `.gitignore` here blocks the common names, but the rule is yours, not the file's. |
| Pasting it into a chat, an LLM prompt, a Linear issue, a Zendesk ticket, or Slack | Every one of those is a durable log with different access controls than the Keychain. Debug by describing the *shape* of the failure, not the secret. |
| Emailing it or sending it as an attachment | No expiry, no audit, no revocation. |
| Sharing it in a screenshot or screen recording | Transcription and OCR make it plaintext again. |
| Putting it in a CSV / plan / report a skill generates | `ctm-number-release` writes plan and report files; they must never contain the key. |
| Storing it per-environment in `~/scripts/env.txt` or similar | World-readable (mode 644), copied by Time Machine, iCloud and Dropbox. That is what `docs/KEYCHAIN-GUIDE.md` exists to fix. |
| Reusing the key across customers | A key maps to one account. Cross-account access via one shared key destroys attribution, and a leak becomes multi-tenant. |

---

## 5. Getting a customer key in the first place

**Do not ask the customer to paste their key into Slack or email.** Choose by need:

1. **You have delegated access** — retrieve it from the approved shared vault
   (1Password / Bitwarden), or from the CTM internal credential store. Never from a
   message.
2. **The customer must supply it** — have them enter it into a form or shared vault item
   that lands directly in your possession, then store it in the Keychain immediately and
   discard the message. If their key only exists in a chat, treat it as already exposed.
3. **Scoped access is enough** — prefer getting read-only access, or having the customer
   run the read-only diagnostics themselves. For `ctm-number-release` this is not
   optional: destruction should be confirmed by the account owner.

When you receive a key by any channel other than a vault, **assume it is compromised and
rotate it after use** (see §7).

---

## 6. Working with customer data, not just keys

The credential is the gate, not the only sensitive thing behind it.

- **Call recordings and transcripts** may contain the customer's end users' personal
  information. `ctm-voiceai-prompt-review` scrubs PII before rendering its report —
  keep that on. Do not disable `src/sanitize.js` to "see the real wording".
- **Minimum necessary data.** Query the account you were asked about, for the date range
  asked about. Do not pull a full call export to answer one question.
- **Account boundaries.** Verify the account id you are pointed at before a write. A
  miskeyed id is how a bulk release hits the wrong customer.
- **Reports are customer-facing artefacts.** Quote representative transcript snippets
  only where they support a recommendation, and never include names, phone numbers,
  addresses, or payment details.

---

## 7. Rotation and retirement

**Rotate immediately** when any of these happen:

- the key was ever typed into a chat, LLM, ticket, log, or plaintext file
- a laptop is lost, stolen, or handed off
- a teammate with access leaves
- the engagement ends

Rotate in the CTM app (*Account settings → API access*), then overwrite the Keychain
entry — no need to delete first:

```bash
security add-generic-password -s ctm-env -a ctm_123456 -U   # hidden prompt
```

Then, when you are done with an account, **remove** the credential:

```bash
security delete-generic-password -s ctm-env -a ctm_123456
```

Do not leave stale customer keys in your Keychain. A key you have forgotten about is a
key nobody rotates.

**Priority order when several keys leaked:** anything that can spend money (telephony,
LLM providers) → anything that can destroy or provision (CTM write access, cloud) →
everything else.

---

## 8. Environment variables

Environment variables are a convenience, not a storage mechanism — they are visible to
child processes and to `ps eww`.

| Variable | Use |
|---|---|
| `CTM_KEYCHAIN_SERVICE` | Point at a non-default Keychain service (test accounts only). |
| `CTM_ACCOUNT_ID` | Non-secret. Safe to set, useful for scripts. |

Do not add a `CTM_BASIC_AUTH` variable to your shell profile. A few skills accept it as a
documented fallback for local testing only; it must never be exported in a persistent
shell config.

---

## 9. Pre-flight checklist

Before running any skill against a customer account:

- [ ] I am pointed at the **correct account id**.
- [ ] The credential is in the Keychain (`ctm-env` / `ctm_<id>`), not in a file or a shell variable.
- [ ] I have not pasted the key into any chat, ticket, or log in this session.
- [ ] For destructive work (`ctm-number-release`), I have a dry-run plan reviewed and the owner's confirmation.
- [ ] The output directory I am about to write to is ignored by git.
- [ ] I know how to rotate the key when I finish, and who to tell.

---

## 10. If something leaked

1. **Rotate the key now** — do not wait for the impact assessment.
2. **Delete the message** containing it, in every channel it reached.
3. **Report it** to the account owner and in **#ctm-engineering**, stating which account
   and roughly when — never the value itself.
4. **Check usage** for the exposure window: unexpected API activity, number
   provisioning, or releases.
5. **Write it down** in the incident notes so the checklist gets stronger.

Storage is the easy part. Rotation is the part that matters.

---

## Further reading

- [`KEYCHAIN-GUIDE.md`](KEYCHAIN-GUIDE.md) — the full migration guide: inventory what
  you have, import it, patch scripts, verify, and delete the plaintext source.
- MIT-licensed third-party handling patterns are documented per skill in
  `skills/*/README.md`.
