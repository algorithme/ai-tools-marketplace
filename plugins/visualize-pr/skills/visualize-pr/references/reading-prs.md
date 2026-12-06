# Reading a pull request of any size

The page must be accurate before it is pretty: every box, arrow and «new» tag is a claim about the
code. Read enough to make each claim from the code itself, and no more than the tour needs.

## Where the "why" comes from

Search these, in order, and quote or closely paraphrase the reason:

1. the PR description and its linked issues (`pr.json` → `body`, `issues`)
2. commit messages (`commits`), especially their bodies
3. the discussion (`comments`, `reviews`, `review_comments`): authors often explain a choice when asked
4. comments, ADRs, changelogs or docs added in the diff itself

Cite the source in `why_source`. When none of them gives a reason, leave `why` empty. A guessed
motive presented as the author's intent misleads the reviewer more than a missing one.

## Budgets by size

Count the files and lines in the triage's persistence, model, api and code groups. Tests, styles, docs,
config and noise do not make a PR large, although they still appear in the package map.

| Size | Approach |
|---|---|
| small (≤ 10 files, ≤ 400 lines) | Read every diff, usually 2 or 3 stops. |
| medium (≤ 40 files, ≤ 2 000 lines) | Read the persistence, model, api and code diffs completely. Skim tests for behaviour. 3 to 6 stops. |
| large (> 40 files or > 2 000 lines) | Cluster first (below), then read per cluster. Use 5 to 9 stops, zoomed. |

### Clustering a large PR

1. Group files by top-level module, service, package or bounded context. Use the package map's
   folders as a starting point, then merge folders that change together.
2. For each cluster, note in one line what it gains or loses. That list becomes the component stop.
3. Give each cluster that changes the data model, the schema or a flow its own class, er or sequence stop.
   Clusters with mechanical changes (renames, dependency bumps, generated code) get one sentence in
   the story of the nearest stop, and they stay visible in the package map.
4. When clusters are independent and the PR is very large, read them in parallel with sub-agents.
   Give each one its cluster's file list, `pr.json` and the patches directory. Ask for facts, not prose:
   types and their members, tables and columns, calls between components, and states and transitions,
   each marked added, changed or removed with file and line. Also ask for a one-line note per file
   on what changed in it. You draw from the facts they return and use their notes as `file_notes`.

### When GitHub omits a diff

`fetch_pr.py` marks files whose patch GitHub did not return (very large diffs). Read those at head,
and at base if needed (`gh api -H "Accept: application/vnd.github.raw" "repos/<repo>/contents/<path>?ref=<sha>"`),
or use a local checkout (`git fetch origin pull/<N>/head`, then `git diff <base>...FETCH_HEAD -- <path>`).

## Where models and schemas usually live

Use this to find the data and persistence model quickly, and confirm it by reading.

| Stack | Data model | Persistence / schema |
|---|---|---|
| Java / Kotlin (Spring, JPA) | `@Entity`, `record`, `domain/`, `model/` | `db/migration/V*__*.sql` (Flyway), Liquibase changelogs, `*Repository` |
| Python (Django) | `models.py` | `migrations/00*_*.py` |
| Python (SQLAlchemy, Pydantic) | `models/`, `schemas/`, `BaseModel` | `alembic/versions/*.py` |
| TypeScript (Prisma, TypeORM, Drizzle) | `schema.prisma` models, `@Entity` classes, `pgTable` | `prisma/migrations/*/migration.sql`, `migrations/` |
| Ruby on Rails | `app/models/*.rb` | `db/migrate/*.rb`, `db/schema.rb` |
| Go | structs with `db:` / `gorm:` tags | `migrations/*.sql`, goose, atlas |
| Rust | structs deriving `FromRow`, `Queryable`, serde types | `migrations/*.sql` (sqlx, diesel), `schema.rs` |
| C# (.NET, EF Core) | entity classes, `DbContext` | `Migrations/*.cs` |
| APIs and events | DTOs, `.proto`, OpenAPI, GraphQL SDL, Avro | Kafka topics, queues and caches appear as components or datastores |
