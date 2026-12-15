#!/usr/bin/env python3
"""Read Linear projects and their context (docs, links, milestones, issues).

Verified against the Linear GraphQL API, Dec 2026. Read-only.

Usage:
  linear_projects.py list [--state S] [--lead NAME] [--limit N] [--after C] [--archived]
  linear_projects.py search TERM [--limit N] [--after C]
  linear_projects.py get ID [--limit N]
  linear_projects.py docs ID [--limit N] [--content]
  linear_projects.py links ID [--limit N]
  linear_projects.py milestones ID [--limit N]
  linear_projects.py updates ID [--limit N]
  linear_projects.py issues ID [--limit N]
  linear_projects.py statuses

ID is a project identifier (P-PRODTEC-222) or slug — not a UUID.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

API = "https://api.linear.app/graphql"
KEY_PATH = os.path.expanduser("~/.config/linear/api_key")


def read_key():
    try:
        key = open(KEY_PATH).read().strip()
    except OSError:
        sys.exit("error: no Linear key at %s" % KEY_PATH)
    if not key:
        sys.exit("error: Linear key file is empty")
    return key


def gql(query, variables=None):
    body = {"query": query}
    if variables:
        body["variables"] = variables
    req = urllib.request.Request(
        API,
        data=json.dumps(body).encode(),
        headers={
            "Authorization": read_key(),  # personal key, no "Bearer " prefix
            "Content-Type": "application/json",
        },
    )
    try:
        out = json.loads(urllib.request.urlopen(req).read())
    except urllib.error.HTTPError as e:
        try:
            out = json.loads(e.read())
        except Exception:
            sys.exit("error: HTTP %s from Linear" % e.code)
    if "errors" in out:
        msg = out["errors"][0].get("message", "unknown error")
        sys.exit("error: %s" % msg)
    return out["data"]


# ---- queries (all verified) ------------------------------------------------

LIST_Q = """
query List($first: Int!, $after: String, $filter: ProjectFilter, $inc: Boolean) {
  projects(first: $first, after: $after, filter: $filter, includeArchived: $inc) {
    nodes { id name identifier slugId url status { name type } progress health
            lead { name } startDate targetDate description updatedAt archivedAt }
    pageInfo { hasNextPage endCursor }
  }
}
"""

SEARCH_Q = """
query Search($term: String!, $first: Int!, $after: String) {
  searchProjects(term: $term, first: $first, after: $after) {
    nodes { id name identifier slugId url status { name type } progress }
    pageInfo { hasNextPage endCursor }
  }
}
"""

GET_Q = """
query Get($id: String!, $n: Int!) {
  project(id: $id) {
    id name identifier slugId url progress health priority
    status { name type }
    lead { name email }
    creator { name }
    startDate targetDate createdAt updatedAt archivedAt
    description content
    teams(first: 10) { nodes { name key } }
    members(first: 20) { nodes { name } }
    initiatives(first: 10) { nodes { name } }
    projectMilestones(first: $n) { nodes { id name progress targetDate } }
    documents(first: $n) { nodes { id title slugId url updatedAt } }
    externalLinks(first: $n) { nodes { id label url } }
    attachments(first: $n) { nodes { id title url } }
    projectUpdates(first: $n) { nodes { id body health createdAt user { name } } }
    issues(first: $n, orderBy: updatedAt) { nodes { identifier title state { name type } updatedAt } }
  }
}
"""

DOCS_Q = """
query Docs($id: String!, $n: Int!, $content: Boolean!) {
  project(id: $id) {
    identifier name
    documents(first: $n) { nodes { id title slugId url updatedAt content @include(if: $content) } }
  }
}
"""

LINKS_Q = """
query Links($id: String!, $n: Int!) {
  project(id: $id) { identifier name externalLinks(first: $n) { nodes { id label url } } }
}
"""

MILESTONES_Q = """
query Milestones($id: String!, $n: Int!) {
  project(id: $id) { identifier name projectMilestones(first: $n) { nodes { id name progress targetDate } } }
}
"""

UPDATES_Q = """
query Updates($id: String!, $n: Int!) {
  project(id: $id) { identifier name projectUpdates(first: $n) { nodes { id body health createdAt user { name } } } }
}
"""

ISSUES_Q = """
query Issues($id: String!, $n: Int!) {
  project(id: $id) { identifier name
    issues(first: $n, orderBy: updatedAt) { nodes { identifier title state { name type } updatedAt } pageInfo { hasNextPage endCursor } } }
}
"""

STATUSES_Q = """
query { projectStatuses(first: 50) { nodes { name type position } } }
"""


def page(data):
    conn = data
    pi = conn.get("pageInfo") or {}
    return {"nodes": conn.get("nodes", []), "has_next": pi.get("hasNextPage"),
            "next_cursor": pi.get("endCursor")}


def build_filter(args):
    f = {}
    if getattr(args, "state", None):
        # Verified: ProjectFilter.state (StringComparator) is a no-op and returns
        # everything. The real lifecycle filter is status.type.
        f["status"] = {"type": {"eq": args.state}}
    if getattr(args, "lead", None):
        f["lead"] = {"name": {"eq": args.lead}}
    # Archived projects are excluded by includeArchived=false (the default);
    # ProjectFilter has no archivedAt field, so never put one here.
    return f or None


def cmd_list(args):
    data = gql(LIST_Q, {"first": args.limit, "after": args.after,
                        "filter": build_filter(args), "inc": bool(args.archived)})
    out = page(data["projects"])
    return out


def cmd_search(args):
    return page(gql(SEARCH_Q, {"term": args.term, "first": args.limit, "after": args.after})["searchProjects"])


def cmd_get(args):
    p = gql(GET_Q, {"id": args.id, "n": args.limit})["project"]
    if p is None:
        sys.exit("error: project not found: %s" % args.id)
    return p


def cmd_docs(args):
    p = gql(DOCS_Q, {"id": args.id, "n": args.limit, "content": bool(args.content)})["project"]
    if p is None:
        sys.exit("error: project not found: %s" % args.id)
    return p


def cmd_links(args):
    p = gql(LINKS_Q, {"id": args.id, "n": args.limit})["project"]
    if p is None:
        sys.exit("error: project not found: %s" % args.id)
    return p


def cmd_milestones(args):
    p = gql(MILESTONES_Q, {"id": args.id, "n": args.limit})["project"]
    if p is None:
        sys.exit("error: project not found: %s" % args.id)
    return p


def cmd_updates(args):
    p = gql(UPDATES_Q, {"id": args.id, "n": args.limit})["project"]
    if p is None:
        sys.exit("error: project not found: %s" % args.id)
    return p


def cmd_issues(args):
    p = gql(ISSUES_Q, {"id": args.id, "n": args.limit})["project"]
    if p is None:
        sys.exit("error: project not found: %s" % args.id)
    return p


def cmd_statuses(args):
    return gql(STATUSES_Q)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add_common(p, limit=20):
        p.add_argument("--limit", type=int, default=limit)
        p.add_argument("--after", default=None)

    p = sub.add_parser("list")
    add_common(p, 20)
    p.add_argument("--state", choices=["backlog", "planned", "started", "completed", "canceled", "paused"])
    p.add_argument("--lead")
    p.add_argument("--archived", action="store_true")
    p.set_defaults(fn=cmd_list)

    p = sub.add_parser("search")
    p.add_argument("term")
    add_common(p, 10)
    p.set_defaults(fn=cmd_search)

    p = sub.add_parser("get")
    p.add_argument("id")
    add_common(p, 20)
    p.set_defaults(fn=cmd_get)

    p = sub.add_parser("docs")
    p.add_argument("id")
    add_common(p, 20)
    p.add_argument("--content", action="store_true")
    p.set_defaults(fn=cmd_docs)

    for name in ("links", "milestones", "updates", "issues"):
        p = sub.add_parser(name)
        p.add_argument("id")
        add_common(p, 20)
        p.set_defaults(fn={"links": cmd_links, "milestones": cmd_milestones,
                           "updates": cmd_updates, "issues": cmd_issues}[name])

    p = sub.add_parser("statuses")
    p.set_defaults(fn=cmd_statuses)

    args = ap.parse_args()
    if getattr(args, "limit", 0) > 100:
        sys.exit("error: --limit max is 100")
    print(json.dumps(args.fn(args), indent=1))


if __name__ == "__main__":
    main()
