# ctm-linear-projects

Read Linear projects and the context they carry — overview Markdown, project
documents, external links, milestones, status updates, and the issues in the
project. The `ctm_linear` connector only exposes issue tools; this skill fills
the project gap.

**Read-only.** No create, update, archive, or delete.

## Credentials

| Field | Value |
|---|---|
| File | `~/.config/linear/api_key` |
| Value | Linear personal API key (`lin_api_…`) |
| Header | `Authorization` verbatim — no `Bearer ` prefix |

Never pass the key as a CLI argument or write it into a report. See
[`../../docs/SECRETS-POLICY.md`](../../docs/SECRETS-POLICY.md).

## Usage

```bash
S=scripts/linear_projects.py

python3 $S list --limit 20
python3 $S list --state started --lead "Anand Siva"
python3 $S search "homepage"
python3 $S get P-PRODTEC-222
python3 $S docs P-PRODTEC-222 --content
python3 $S links P-PRODTEC-222
python3 $S milestones P-PRODTEC-222
python3 $S updates P-PRODTEC-222
python3 $S issues P-PRODTEC-222 --limit 50
python3 $S statuses
```

All subcommands print JSON to stdout; errors go to stderr. `--limit` caps
page size at 100. `list` and `search` accept `--after <next_cursor>`.

## Inputs and outputs

- **Input:** a project identifier (`P-PRODTEC-222`) or slug, or a search term.
- **Output:** JSON. `get` includes the overview, status/lead/health/progress
  and nested documents, links, milestones, updates, and issues.

## Notes

- `project(id:)` does not accept a UUID — use the identifier or slug.
- Real field names: `projectMilestones`, `externalLinks` (not `milestones`,
  `resources`).
- `ProjectFilter.state` is ignored; the working lifecycle filter is
  `status: { type: { eq: … } }`.
- A single query nesting projects + per-project issues/docs exceeds Linear's
  complexity limit (10000); list flat, then read one project.
- Full schema reference: [`reference/project-schema.md`](reference/project-schema.md).

## Provenance

Authored in-house for CTM, Dec 2026. No external code.
