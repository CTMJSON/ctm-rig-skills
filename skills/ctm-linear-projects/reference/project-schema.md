# Linear Project — verified schema notes (Dec 2026)

Everything here was run against `https://api.linear.app/graphql` on the CTM
workspace. Field spellings and argument types are exact.

## Projecttype — fields used

| Field | Type | Notes |
|---|---|---|
| `id` | ID! | UUID. **Not** accepted by `project(id:)` |
| `name` | String! | |
| `identifier` | String! | e.g. `P-PRODTEC-222` (note the `P-` prefix) |
| `slugId` | String! | URL slug, accepted by `project(id:)` |
| `url` | String! | canonical `https://linear.app/ctm/project/…` |
| `description` | String! | short plain text |
| `content` | String | long Markdown overview |
| `status { name type }` | ProjectStatus! | `type` ∈ backlog / planned / started / completed / canceled |
| `lead { name email }` | User | nullable |
| `creator { name }` | User | nullable |
| `progress` | Float | 0–1 |
| `health` | enum | nullable (`ProjectUpdateHealthType`) |
| `priority` | Int | |
| `startDate`, `targetDate` | TimelessDate | nullable |
| `archivedAt` | DateTime | null while active |
| `teams(first:)` | TeamConnection | |
| `members(first:)` | UserConnection | per-project members |
| `initiatives(first:)` | InitiativeConnection | e.g. "Project Phoenix" |
| `projectMilestones(first:)` | ProjectMilestoneConnection | **not** `milestones` |
| `documents(first:)` | DocumentConnection | `id title slugId url updatedAt content` |
| `externalLinks(first:)` | EntityExternalLinkConnection | **not** `resources`; `id label url` |
| `attachments(first:)` | ProjectAttachmentConnection | `id title url` |
| `projectUpdates(first:)` | ProjectUpdateConnection | `body health createdAt user{name}` |
| `comments(first:)` | CommentConnection | `body createdAt user{name}` |
| `issues(first:, orderBy:)` | IssueConnection | `identifier title state{name type} updatedAt` |
| `labels(first:)` | ProjectLabelConnection | |
| `documentContent` | DocumentContent | single content doc |

Connection arguments: `filter, before, after, first, last, includeArchived,
orderBy`. `issues` also accepts `orderBy: updatedAt`.

## Queries and arguments

```
project(id: String!): Project      # identifier or slug — NOT a UUID
projects(filter: ProjectFilter, includeArchived: Boolean, first, after,
         orderBy, before, last): ProjectConnection
searchProjects(term: String!, first, after, teamId, includeComments,
               includeArchived, orderBy): ProjectSearchResultConnection
projectStatuses(first, after): ProjectStatusConnection
```

- `project(id:)` with a UUID → `Entity not found: Project`.
- `projectStatuses { nodes { name type position } }` lists the workspace's
  custom statuses (e.g. "Development" → started, "Unrefined" → backlog).
- `projects` ordering: default is by sort order (`prioritySortOrder`).
  `searchProjects` relevance order.
- `searchProjects` is cursor-paginated with `pageInfo.endCursor`; a cursor is
  tied to the `first` it was produced with (`Argument Validation Error` if
  mismatched).

## ProjectFilter — verified behaviour

```
name:    { containsIgnoreCase: "homepage" }        works
lead:    { name: { eq: "Anand Siva" } }            works
status:  { type: { eq: "started" } }               works  ← use this
status:  { name: { eq: "Development" } }           works (exact custom name)
state:   { eq: "started" }                         ACCEPTED BUT IGNORED
```

- `state` (StringComparator) returns the unfiltered list for any value.
- There is no `archivedAt` field; `archivedAt` in a filter fails validation
  (`Did you mean "canceledAt"`).
- `health`, `priority`, `startedAt`, `completedAt`, `canceledAt`,
  `hasBlockedByRelations` etc. exist as fields but are not needed here.

## Complexity limit

`Query too complex … Complexity: 26930. Maximum allowed complexity: 10000`
was returned for one query nesting `projects(first:100)` + per-project
`issues(50)` + docs + links + attachments + milestones. Rule: **list first
(flat fields only), then read one project's connections.** The script follows
this: `list`/`search` are flat, `get`/`docs`/`links`/… are per-project.

## Mutation names (reference only — this skill never calls them)

`projectCreate`, `projectUpdate`, `projectArchive`, `projectDelete`,
`projectMilestoneCreate`, `projectMilestoneUpdate`, `projectUpdateCreate`,
`projectRelationCreate`, `projectLabelCreate`. Any write needs explicit
confirmation and a prepare/review step; do not call these from this skill.
