"""Shared config for bulk number provisioning.

Set these once per project. Everything else reads from here so the pipeline
can be pointed at a different account/sheet without editing each script.
"""
import os
import subprocess

# --- account + auth -------------------------------------------------------
ACCOUNT_ID = os.environ.get("CTM_ACCOUNT_ID", "")
KEYCHAIN_SERVICE = os.environ.get("CTM_KEYCHAIN_SERVICE", "ctm-env")
# keychain account name holding the Basic Auth base64 credential
KEYCHAIN_ACCOUNT = os.environ.get("CTM_KEYCHAIN_ACCOUNT", f"ctm_{ACCOUNT_ID}")

# --- sheet ---------------------------------------------------------------
# Working CSV lives OUTSIDE ~/Downloads: macOS TCC blocks LaunchAgents from
# writing there, which silently breaks scheduled runs.
# Use an absolute path.
SHEET = os.environ.get("CTM_SHEET", "")
WORKDIR = os.environ.get("CTM_WORKDIR", os.path.dirname(os.path.abspath(__file__)))


class CredentialMissing(RuntimeError):
    """Raised when the keychain entry cannot be read. Message never holds the value."""


def basic_auth():
    """Return the Basic-auth blob. Held in memory; never printed or logged.

    Uses -w with capture_output so the secret is the entirety of stdout and is
    never mixed with the item record. Do not add -g: it writes the secret to
    stderr, where an exception repr will happily print it.
    """
    if not KEYCHAIN_ACCOUNT or KEYCHAIN_ACCOUNT == "ctm_":
        raise CredentialMissing(
            "Set CTM_ACCOUNT_ID (or CTM_KEYCHAIN_ACCOUNT). Expected keychain entry: "
            f"service '{KEYCHAIN_SERVICE}', account 'ctm_<account_id>'.")
    # Deliberately not check=True: CalledProcessError embeds captured output.
    proc = subprocess.run(
        ["security", "find-generic-password", "-s", KEYCHAIN_SERVICE,
         "-a", KEYCHAIN_ACCOUNT, "-w"],
        capture_output=True, text=True)
    value = (proc.stdout or "").strip()
    if proc.returncode != 0 or not value:
        raise CredentialMissing(
            "Credential not found. Store it with a hidden prompt so it never enters "
            f"shell history: security add-generic-password -s {KEYCHAIN_SERVICE} "
            f"-a {KEYCHAIN_ACCOUNT} -U   (service '{KEYCHAIN_SERVICE}')")
    return value


# Canonical host. api.calltrackingmetrics.com answers identically, but next_page
# links come back absolute, so one host avoids bouncing between them.
BASE = f"https://api.ctm.com/api/v1/accounts/{ACCOUNT_ID}"

# Server caps a page at 100 rows regardless of what is asked for.
PER_PAGE = 100

# Toll-free prefixes we never auto-buy (no/rare carrier-A inventory)
TOLLFREE = {'800','833','844','855','866','877','888','822','880','887','889','899'}
# 800 specifically has produced zero inventory in practice
TOLLFREE_DEAD = {'800'}
