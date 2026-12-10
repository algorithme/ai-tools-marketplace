# Reading a pull request of any size

The page must be accurate before it is pretty: every box, arrow and «new» tag is a claim about the
code. Read enough to make each claim from the code itself, and no more than the page needs.

## Where the "why" comes from

Search these, in order, and quote or closely paraphrase the reason:

1. the PR description and its linked issues (`pr.json` → `body`, `issues`)
2. commit messages (`commits`), especially their bodies
3. the discussion (`comments`, `reviews`, `review_comments`): authors often explain a choice when asked
4. comments, ADRs, changelogs or docs added in the diff itself

Cite the source in `why_source`. When none of them gives a reason, leave `why` empty. A guessed
motive presented as the author's intent misleads the reviewer more than a missing one.

## Budgets by size

Count the files and lines in the triage's persistence, model, api, code and ui groups. Tests, styles, docs,
config and noise do not make a PR large, although they still appear in the file table.

| Size | Approach |
|---|---|
| small (≤ 10 files, ≤ 400 lines) | Read every diff. Usually one figure per section that applies. |
| medium (≤ 40 files, ≤ 2 000 lines) | Read the persistence, model, api and code diffs completely. Skim tests for behaviour. |
| large (> 40 files or > 2 000 lines) | Cluster first (below), then read per cluster. Zoom: one figure per cluster. |

### Clustering a large PR

1. Group files by top-level module, service, package or bounded context. Use their folders as a
   starting point, then merge folders that change together.
2. For each cluster, note in one line what it gains or loses. The clusters become the overview's boxes.
3. Give each cluster that changes the data model, the schema or a flow its own class, table or
   sequence figure in the matching section. Clusters with mechanical changes (renames, dependency
   bumps, generated code) get a line in the file table and no figure.
4. When clusters are independent and the PR is very large, read them in parallel with sub-agents.
   Give each one its cluster's file list, `pr.json` and the patches directory. Ask for facts, not prose:
   types and their members, tables and columns, calls between components, and states and transitions,
   each marked added, changed or removed with file and line. Also ask for a one-line note per file
   on what changed in it, each test with its file, line and the behaviour it checks, and every limit
   the cluster documents, with where. You draw from the facts they return and use their notes in `files`.

### When GitHub omits a diff

`fetch_pr.py` marks files whose patch GitHub did not return (very large diffs). Read those at head,
and at base if needed (`gh api -H "Accept: application/vnd.github.raw" "repos/<repo>/contents/<path>?ref=<sha>"`),
or use a local checkout (`git fetch origin pull/<N>/head`, then `git diff <base>...FETCH_HEAD -- <path>`).

## Use cases and test levels

A use case is something a user or another system can now do, or do differently, in the PR's own
terms: "set an order's status", "retry a failed upload". List the ones the PR adds or changes, then
find the tests for each: the PR's tests first, then existing tests that exercise the same code
(search the test folders for the functions, routes or tables involved). Sort each test by what it
crosses, not by its folder name, which is only a hint:

- **unit:** one function or class, with its collaborators faked or absent;
- **integration:** a real boundary inside the process or next to it: a database, the file
  system, an HTTP server started by the test, another module's real implementation;
- **end-to-end:** the system driven through its public entry point (CLI, HTTP API, browser, job
  queue) the way a user or caller would.

A test that sends requests to the app's router in-process is integration, even against a real
database; end-to-end starts the system and drives it from outside.

A level with no test stays empty and reads "none found". Do not call it a gap or a risk.

## Code worth excerpting

Excerpt only code a reviewer must read to trust the diagrams, in no fixed number:

- **rule:** a check or branch that decides an outcome (a permission, a validation, a limit);
- **signature:** a public contract that changes (a function, route, message or schema shape);
- **write:** where data reaches storage or the outside world (an insert, update or delete, a
  transaction, a message or call out). A read that decides what a caller sees is a rule.

Leave out boilerplate, renames, imports, wiring and tests. Never excerpt secrets or generated files.

## Limits

Report only limits the PR documents: a "limitations" or "out of scope" part of the description,
a `shortcut:`, TODO or similar marker the repository uses, added in the diff, an ADR's consequences, or an author's reply in the
discussion. Quote where each comes from in `source`. A limit you notice yourself is a review
finding, and this page is not a review.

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
