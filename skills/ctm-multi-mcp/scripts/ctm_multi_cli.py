"""Command-line access to ctm-multi-mcp tools, with Keychain credential lookup.

The MCP server reads its parent/reseller credential from the CTM_BASIC_AUTH
environment variable. For terminal and agent use we would rather not paste the
blob into every shell, so this module resolves it from the macOS Keychain
(service ``ctm-env``, the same store ``setkey`` writes to) when CTM_BASIC_AUTH
is not already set in the environment.

Resolution order for the credential:
  1. $CTM_BASIC_AUTH            (explicit override, highest priority)
  2. $CTM_KEYCHAIN_SERVICE      default "ctm-env"
     $CTM_KEYCHAIN_ACCOUNT      default "CTM_BASIC_AUTH", with tracked
                                fallbacks: CTM_<id> for $CTM_ACCOUNT_ID,
                                CTM_BASIC_AUTH_<id>, then the sole account key
                                if exactly one ctm_* / CTM_* credential exists.

Set CTM_KEYCHAIN_ACCOUNT to pin one account when several are stored.

Usage:
    python3 ctm_multi_cli.py --help
    python3 ctm_multi_cli.py tools
    python3 ctm_multi_cli.py creds
    python3 ctm_multi_cli.py raw /accounts/576099/calls --start_date 2026-11-01
    python3 ctm_multi_cli.py call_export --start_date 2026-11-01 --end_date 2026-11-07
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
from typing import Any

def _ensure_package_importable() -> None:
    """Make `import ctm_multi_mcp` work whether this file lives inside the
    installed package or was copied standalone into a skill's scripts/ dir.

    Lookup order:
      1. Already importable (installed via pip / PYTHONPATH).
      2. $CTM_MULTI_MCP_HOME/src            (explicit checkout)
      3. Walk up from this file looking for a ../src/ctm_multi_mcp package
      4. Common checkout locations ($HOME/scripts/ctm-multi-mcp, $HOME/src/...)
    """
    import pathlib

    try:
        import ctm_multi_mcp  # noqa: F401
        return
    except ImportError:
        pass

    candidates: list[pathlib.Path] = []
    env_home = os.environ.get("CTM_MULTI_MCP_HOME", "").strip()
    if env_home:
        candidates.append(pathlib.Path(env_home).expanduser() / "src")

    here = pathlib.Path(__file__).resolve()
    for parent in here.parents:
        candidates.append(parent / "src")

    home = pathlib.Path.home()
    candidates.append(home / "scripts" / "ctm-multi-mcp" / "src")
    candidates.append(home / "src" / "ctm-multi-mcp" / "src")

    for candidate in candidates:
        if (candidate / "ctm_multi_mcp" / "__init__.py").is_file():
            sys.path.insert(0, str(candidate))
            return

    raise SystemExit(
        "ctm-multi-mcp is not importable.\n"
        "\n"
        "Install it, or point at a checkout:\n"
        "  git clone https://github.com/CTMJSON/ctm-multi-mcp ~/scripts/ctm-multi-mcp\n"
        "  cd ~/scripts/ctm-multi-mcp && python3.12 -m venv .venv && ./.venv/bin/pip install -e .\n"
        "\n"
        "...or set CTM_MULTI_MCP_HOME to the checkout directory."
    )


_ensure_package_importable()

KEYCHAIN_SERVICE_DEFAULT = "ctm-env"
KEYCHAIN_ACCOUNT_DEFAULT = "CTM_BASIC_AUTH"


# --------------------------------------------------------------------------
# Credential resolution
# --------------------------------------------------------------------------
def _keychain_get(service: str, account: str) -> str | None:
    """Read one generic password from the login Keychain. Never logs the value."""
    if sys.platform != "darwin":
        return None
    try:
        out = subprocess.run(
            ["security", "find-generic-password", "-s", service, "-a", account, "-w"],
            capture_output=True,
            text=True,
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    value = out.stdout.strip()
    return value or None


def _keychain_accounts(service: str) -> list[str]:
    """List account names on a Keychain service (no secret values read)."""
    if sys.platform != "darwin":
        return []
    try:
        out = subprocess.run(
            ["security", "dump-keychain"], capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.SubprocessError):
        return []
    accounts: list[str] = []
    current_service = None
    for line in out.stdout.splitlines():
        stripped = line.strip()
        if '"svce"' in stripped and "<blob>" in stripped:
            current_service = stripped.split("<blob>=", 1)[1].strip().strip('"')
        elif '"acct"' in stripped and "<blob>" in stripped:
            if current_service == service:
                accounts.append(stripped.split("<blob>=", 1)[1].strip().strip('"'))
    return accounts


def resolve_basic_auth(verbose: bool = False) -> tuple[str, str]:
    """Return (basic_auth_blob, source_description). Raises RuntimeError if absent."""
    env_value = os.environ.get("CTM_BASIC_AUTH", "").strip()
    if env_value:
        return env_value, "environment (CTM_BASIC_AUTH)"

    service = os.environ.get("CTM_KEYCHAIN_SERVICE", KEYCHAIN_SERVICE_DEFAULT)
    candidates: list[str] = []
    explicit = os.environ.get("CTM_KEYCHAIN_ACCOUNT", "").strip()
    if explicit:
        candidates.append(explicit)
    else:
        candidates.append(KEYCHAIN_ACCOUNT_DEFAULT)
        account_id = os.environ.get("CTM_ACCOUNT_ID", "").strip()
        if account_id:
            # Both casings are in use across CTM tooling; try the lowercase
            # per-account convention first, then the uppercase forms.
            candidates.append(f"ctm_{account_id}")
            candidates.append(f"CTM_{account_id}")
            candidates.append(f"CTM_BASIC_AUTH_{account_id}")
            candidates.append(f"ctm_basic_auth_{account_id}")

    for name in candidates:
        value = _keychain_get(service, name)
        if value:
            return value, f"Keychain {service}/{name}"

    if not explicit:
        # Last resort: exactly one CTM-looking credential stored.
        stored = [a for a in _keychain_accounts(service) if a.startswith(("CTM_", "ctm_"))]
        if len(stored) == 1:
            value = _keychain_get(service, stored[0])
            if value:
                return value, f"Keychain {service}/{stored[0]} (only CTM credential)"

    hint = "\n".join(
        [
            "No CTM parent/reseller credential found.",
            "",
            "Provide one of:",
            "  * set CTM_BASIC_AUTH in the environment (base64 access_key:secret_key), or",
            f"  * store it in the Keychain:  setkey CTM_BASIC_AUTH:<base64 blob>",
            f"    (or setkey CTM_<account_id>:<blob> and export CTM_ACCOUNT_ID=<id>)",
            "",
            "To pick one of several stored credentials, export CTM_KEYCHAIN_ACCOUNT=<name>.",
        ]
    )
    if verbose:
        hint += f"\n\nStored names on service {service!r}: {', '.join(_keychain_accounts(service)) or '(none)'}"
    raise RuntimeError(hint)


def build_client(base_url: str | None = None):
    """Build a CTMClient using Keychain/env credentials."""
    from ctm_multi_mcp.ctm_client import Config, CTMClient, _split_basic_auth

    blob, _source = resolve_basic_auth()
    access_key, secret_key = _split_basic_auth(blob)
    url = (
        base_url
        or os.environ.get("CTM_BASE_URL")
        or "https://api.calltrackingmetrics.com/api/v1"
    ).rstrip("/")
    return CTMClient(Config(access_key=access_key, secret_key=secret_key, base_url=url))


# --------------------------------------------------------------------------
# Tool discovery
# --------------------------------------------------------------------------
def _tool_modules():
    from ctm_multi_mcp.tools import (
        accounts,
        calls,
        contacts,
        geo_routes,
        numbers,
        queues,
        reports,
        schedules,
        sources,
        tags,
        texts,
        users,
        voice_bots,
        voice_menus,
    )

    return (
        accounts, calls, numbers, contacts, sources, queues, voice_bots, voice_menus,
        schedules, geo_routes, users, tags, reports, texts,
    )


def collect_tools() -> dict[str, Any]:
    """Register every tool against a dummy FastMCP and return {name: callable}."""
    from mcp.server.fastmcp import FastMCP

    mcp = FastMCP("ctm-multi-mcp-cli")
    # Tools close over the client at registration, so the client has to be the
    # real one. MultiAccountClient loads accounts lazily on first use, which is
    # inside the running event loop below.
    from ctm_multi_mcp.client import MultiAccountClient
    from ctm_multi_mcp.config import CTMMultiConfig

    multi = MultiAccountClient(build_client())
    config = CTMMultiConfig.from_env()
    if config.has_filter:
        multi.set_filter(config.account_ids, config.account_labels)
    for module in _tool_modules():
        module.register(mcp, multi)
    return {name: tool.fn for name, tool in mcp._tool_manager._tools.items()}


# --------------------------------------------------------------------------
# Argument coercion
# --------------------------------------------------------------------------
def _coerce(tool_fn, argv: list[str]) -> dict[str, Any]:
    """Map --flag value pairs onto the tool signature, typed from annotations."""
    import inspect
    import typing

    sig = inspect.signature(tool_fn)
    accepts_any = any(
        p.kind is inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
    )
    kwargs: dict[str, Any] = {}

    i = 0
    while i < len(argv):
        token = argv[i]
        if not token.startswith("--"):
            raise SystemExit(f"Unexpected argument {token!r}; expected --flag value pairs.")
        key = token[2:].replace("-", "_")
        if "=" in key:
            key, raw = key.split("=", 1)
        elif i + 1 < len(argv) and not argv[i + 1].startswith("--"):
            i += 1
            raw = argv[i]
        else:
            raw = "true"  # bare flag -> boolean true
        i += 1

        if key in sig.parameters or accepts_any:
            param = sig.parameters.get(key)
            annotation = param.annotation if param else str
            ann = str(annotation)
            if ann in ("<class 'int'>",) or annotation is int:
                kwargs[key] = int(raw)
            elif annotation is bool or ann in ("<class 'bool'>",):
                kwargs[key] = raw.strip().lower() not in {"0", "false", "no", "off"}
            else:
                kwargs[key] = raw
        else:
            raise SystemExit(
                f"Unknown flag --{key}. Run `tools {tool_fn.__name__}` for accepted flags."
            )
    return kwargs


# --------------------------------------------------------------------------
# Subcommands
# --------------------------------------------------------------------------
async def _run_tool(name: str, argv: list[str]) -> int:
    tools = collect_tools()
    fn = tools.get(name)
    if fn is None:
        print(f"Unknown tool {name!r}. Known tools: {', '.join(sorted(tools))}", file=sys.stderr)
        return 2
    if argv and argv[0] in {"-h", "--help"}:
        _print_tool_help(name, fn)
        return 0
    kwargs = _coerce(fn, argv)
    result = await fn(**kwargs)
    print(result if isinstance(result, str) else json.dumps(result, indent=2, default=str))
    return 0


def _print_tool_help(name: str, fn) -> None:
    import inspect

    sig = inspect.signature(fn)
    print(f"{name}\n")
    doc = (inspect.getdoc(fn) or "").split("\n\n")
    if doc:
        print(doc[0] + "\n")
    print("Flags (all optional unless noted):")
    for pname, p in sig.parameters.items():
        default = "" if p.default is inspect.Parameter.empty else f" (default: {p.default!r})"
        print(f"  --{pname}{default}")
    print(f"\nFull docstring:\n{inspect.getdoc(fn) or ''}")


def _list_tools() -> int:
    tools = collect_tools()
    for name in sorted(tools):
        doc = (tools[name].__doc__ or "").strip().split("\n")[0]
        print(f"{name:<32} {doc}")
    return 0


async def _raw(path: str, argv: list[str]) -> int:
    params: dict[str, Any] = {}
    i = 0
    while i < len(argv):
        token = argv[i]
        if not token.startswith("--"):
            raise SystemExit(f"Unexpected argument {token!r}; expected --key value")
        key = token[2:].replace("-", "_")
        if "=" in key:
            key, value = key.split("=", 1)
        elif i + 1 < len(argv) and not argv[i + 1].startswith("--"):
            i += 1
            value = argv[i]
        else:
            value = "true"
        params[key] = value
        i += 1

    async with build_client() as client:
        payload = await client.get(path, **params)
    print(json.dumps(payload, indent=2, default=str))
    return 0


async def _creds() -> int:
    service = os.environ.get("CTM_KEYCHAIN_SERVICE", KEYCHAIN_SERVICE_DEFAULT)
    try:
        blob, source = resolve_basic_auth(verbose=True)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    from ctm_multi_mcp.ctm_client import _split_basic_auth

    access_key, _secret = _split_basic_auth(blob)
    print(f"credential source : {source}")
    print(f"access key        : {access_key[:6]}...{access_key[-2:] if len(access_key) > 8 else ''}")
    print(f"secret key        : <hidden, {len(blob)} chars total blob>")
    print(f"base url          : {os.environ.get('CTM_BASE_URL', 'https://api.calltrackingmetrics.com/api/v1')}")
    print(f"keychain service  : {service}")
    print(f"stored names      : {', '.join(_keychain_accounts(service)) or '(none)'}")
    return 0


def _quiet_logging() -> None:
    """Keep httpx/ctm INFO chatter off stdout so piped output stays parseable."""
    import logging

    if os.environ.get("CTM_CLI_VERBOSE"):
        logging.basicConfig(level=logging.INFO)
        return
    logging.basicConfig(level=logging.ERROR)
    for name in ("httpx", "httpcore", "ctm_multi_mcp"):
        logging.getLogger(name).setLevel(logging.ERROR)


def main(argv: list[str] | None = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)
    _quiet_logging()
    if not argv or argv[0] in {"-h", "--help", "help"}:
        print(__doc__)
        return

    command, rest = argv[0], argv[1:]

    if command in {"tools", "list-tools"}:
        raise SystemExit(_list_tools())
    if command in {"creds", "whoami"}:
        raise SystemExit(asyncio.run(_creds()))
    if command == "raw":
        if not rest:
            raise SystemExit("Usage: raw <api/path> [--param value ...]")
        raise SystemExit(asyncio.run(_raw(rest[0], rest[1:])))

    raise SystemExit(asyncio.run(_run_tool(command, rest)))


if __name__ == "__main__":
    main()
