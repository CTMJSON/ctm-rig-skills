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


def basic_auth():
    return subprocess.run(
        ["security", "find-generic-password", "-s", KEYCHAIN_SERVICE,
         "-a", KEYCHAIN_ACCOUNT, "-w"],
        capture_output=True, text=True).stdout.strip()


BASE = f"https://api.calltrackingmetrics.com/api/v1/accounts/{ACCOUNT_ID}"

# Toll-free prefixes we never auto-buy (no/rare carrier-A inventory)
TOLLFREE = {'800','833','844','855','866','877','888','822','880','887','889','899'}
# 800 specifically has produced zero inventory in practice
TOLLFREE_DEAD = {'800'}
