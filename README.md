# Community Mycelium

Community Mycelium is an open-source Django platform for place-based communities, collaborative projects, shared governance, and collective learning.

**Metachrysalis** is the primary experience built on Community Mycelium. It helps people find collaborators, organize real-world Moves, and learn from local action. Participation can be solo, community-based, in person, online, or any combination of those modes. People retain control over what they share and who can see it.

## Features

- **People and communities**: Profiles, Commons, invitations, memberships, and relationships
- **Moves and coordination**: Real-world projects, meetings, tasks, stories, and place-based activity
- **Meetings**: Schedule and manage community meetings
- **Access Control (ACL)**: Granular permission management for different user roles
- **Composable participation**: The website supports an active in-person game and community process without requiring every participant to work in the same mode
- **Modern UI**: Styled with Tailwind CSS for a responsive and beautiful interface

## Prerequisites

- Python 3.10 or newer and Django 5.2 or newer (the local setup uses the `django` Conda environment in WSL)
- A configured database (the current local setup uses MySQL)
- Node.js 20.19+ or a newer LTS release and npm (for frontend assets)

The frontend overrides the typography plugin's pinned selector parser with a
patched 6.x release until the plugin updates its dependency.

## Local Development Setup

1. **Clone the repository**

   ```bash
   git clone <repository-url>
   cd CommunityMycelium
   ```

2. **Set up environment variables**

   ```bash
   cp mycelium/.env-example mycelium/.env
   ```

   Edit the `.env` file with your desired configuration.

3. **Activate the environment and prepare a new database**

   ```bash
   conda activate django
   python mycelium/manage.py migrate
   make createsuperuser
   ```

   Run migrations and create a superuser when setting up a new database. Check
   the database settings before running commands against an existing database.

4. **Start the development server**

   ```bash
   make local
   ```

The application should now be running at `http://localhost:8000`

## Available Make Commands

- `make local` - Start the Django development server
- `make test` - Run the isolated baseline tests
- `make migrate` - Generate and run database migrations
- `make createsuperuser` - Create a new superuser
- `make shell` - Open a Django shell
- `make collectstatic` - Collect static files
- `make setup-groups` - Set up several application roles

Review the Makefile before using `clean`, `scratch`, or the seeding targets;
they do not start a development server.

## Project Structure

```
mycelium/
├── apps/
│   ├── acl/         # Access Control Layer
│   ├── meetings/    # Meeting management
│   ├── users/       # User management
│   └── core/        # Dashboard/Home
├── config/          # Django settings
├── static/          # Static files (CSS, JS)
├── templates/       # HTML templates
└── manage.py        # Django management script
```

## Development

### Capability refactoring

A Capability is a composable unit of application behavior; a Seedpack is a
collection of Capabilities and data. A Capability may contain multiple Django
apps and should own its feature templates, routes, models, and migrations, while
declaring its required dependencies and optional integrations. Shared platform
services remain separate.

The initial, deliberately partial catalog is in
`mycelium/apps/core/capability_catalog.py`; catalogued Capabilities provide their
metadata in their respective app directories. Each entry declares a stable ID, owned
Django apps, required Capability IDs, required platform apps, and informational
integrations with descriptions and current coupling notes. `requires` describes
hard dependencies; `integrates_with` does not add dependencies or enable
integrations. Integration IDs can refer to
Capabilities not yet catalogued, and do not imply those integrations are
already optional in the current implementation.

Run `python mycelium/manage.py check_capabilities` to resolve the catalogued
requirements and check their Django apps are installed; pass Capability IDs to
check a subset. The command detects missing requirements, cycles, duplicate
IDs/app ownership, and missing declared apps. It does not inspect all imports
or model relationships, activate apps, check deployment readiness, or guarantee
that an app can be disabled. Uncatalogued Capabilities and their dependencies
are not checked. This is not an installer.

Staff can view the partial catalog at `/core/capabilities/` or via the mobile
navigation menu. Superusers can activate or deactivate Capitals, Locations,
Bioregions, Challenges, Metacrisis Facets, Stories, Social Roles, Pitfalls, Bookmarks, and Moves there; all are active by default for existing installations. Deactivation hides
Capitals pages,
Location and Move fields, Story connections, and favourites without deleting
their data, and reactivation restores them. Deactivating Locations similarly
hides its pages, selections and related map overlays across people, communities,
moves, stories, and bioregions while retaining their links and data. Its
integration with Capitals is available only when both are active. Stories,
bioregion maps, personal free-text locations, and private onboarding locations
remain available. Deactivating Bioregions hides its pages and connections to
Locations, Commons, Challenges, Moves, communities, people, and Stories, without
deleting links. Its API endpoint and related API fields are also unavailable;
API writes containing those fields are rejected while it is inactive.
Onboarding and invitations remain available without selecting a Bioregion;
existing invitations and relationships are retained. Challenge visibility still
uses existing Bioregion links, even while Bioregions is inactive. Deactivating
Challenges hides its pages and API, Bioregion challenge lists and imports, Story
connections, and favourites, while retaining records and links. These are
feature switches, not security or data-access boundaries. Deactivating Metacrisis
Facets hides its pages, profile and orientation selections, Challenge fields and
filters, Story connections, and favourites. API writes to Facet fields are
rejected while inactive. Bioregion Challenge imports must omit `facet_title`
while inactive; existing Facet links are preserved. Orientation can be completed
without Facets, and the Reflect starter Move uses an experience-based Story
instead. Existing selections, progress, and attachments are retained.
Deactivating Stories hides its pages and API, Story tabs and character
attachments, Bioregion map overlays, favourites, and Move Story and community
note controls. Existing Stories, media, links, attachments, and permissions are
retained for reactivation. Orientation remains available, but its Reflect
starter Move cannot be selected while Stories is inactive; existing Moves are
not changed. This switch does not remove the Django app or provide a security
boundary.
Deactivating Social Roles hides its pages, profile and orientation selections,
Story connections, and favourites. Explicit Social Role changes through forms
or the API are rejected while inactive. Existing selections, relationship IDs,
permissions, progress, and Story attachments are retained. Orientation remains
available without Social Roles, and its Reflect Move uses a contribution-based
Story instead. Stories and Social Roles can be activated independently.
Deactivating Pitfalls hides its pages, profile and orientation selections, Story
connections, and favourites. Explicit Pitfall changes through forms or the API
are rejected while inactive. Existing selections, relationship IDs, permissions,
progress, and Story attachments are retained. Orientation remains available and
its Reflect Move uses a lesson-based Story instead. Stories and Pitfalls can be
activated independently.
Deactivating Bookmarks hides favourite controls and routes and disables
favourite-first sorting. Existing favourites are retained for reactivation.
Orientation's Explore Move uses browsing steps while Bookmarks is inactive;
existing Moves are not changed. Bookmarks and Stories can be activated
independently.
Deactivating Moves hides Move pages and both Move/Project API aliases, Move
tabs and map overlays, Story connections, and Move favourites. Move-Capital
Story connections require both Moves and Capitals to be active. Existing Moves,
steps and their progress, permissions, relationships, attachments and favourites
are retained. Orientation can finish without a starter Move; one is not created
automatically on reactivation. Existing Relationship proposals involving Moves
remain visible but cannot be answered or countered while Moves is inactive; new
Move proposals are unavailable. Other proposals, Tasks and Meetings continue.
Moves is a separate switch within the broader Coordination grouping, not an
independently removable Django app.
Stories can also connect to a person's individual Social Role, Metacrisis Facet,
or Pitfall from their character page or the Story connection chooser. These
connections require permission to view and change that relationship; their
details are shown only to viewers allowed to see it. Editing a Story preserves
connections the editor cannot manage, as well as inactive Facet connections.
The catalog also shows declared requirements, integrations, reverse
relationships among catalogued Capabilities, and installed Django apps.
Downloads, versions, updates, and activation of other Capabilities are not
managed yet. Installed Django apps do not establish Capability activation.

Before deploying this change, back up the application database and apply the
new core migration (`python mycelium/manage.py migrate core 0001_capability_state`)
in the application's configured environment. The application cannot render
pages using the new code until that migration has been applied. This targeted
command does not apply the separate pending Commons migration; follow its
backup and duplicate-check instructions before applying that migration.

Capitals is the first template-ownership slice: its templates live with the
Capitals app, under `apps/capitals/templates/capitals/`, and retain their
existing template names. Project-wide templates still take precedence, so
deployments may override those names. Capitals remains required by current
Projects and Locations models and is referenced by other shared application
code; it cannot yet be safely uninstalled independently.
The Capitals-specific fields and relationship saving for Location and Move
forms live in the Capitals app. Their join models and historical migrations
still depend on Capitals, so deactivation does not uninstall its Django app or
remove its tables. Locations has similar historical model and migration
dependencies with Bioregions, people, communities, Moves, and Stories.
Bioregions, Challenges, and Metacrisis Facets also have historical model and migration dependencies
on other Capabilities. Independently removing these Django apps remains future work.

### Automated baseline tests

In WSL, activate the same `django` Conda environment used for `make local`,
then run from the repository root:

```bash
conda activate django
make test
```

The suite uses an in-memory SQLite database, not the database configured in
`mycelium/.env`. It tests the non-Megachart application; Megachart is excluded
because its source is not tracked in this repository. Local app migrations are
disabled for these tests because some contain MySQL-specific SQL. Consequently,
this suite does not verify migrations or MySQL-specific behavior. GitHub Actions
runs the same SQLite baseline on pushes and pull requests.

To run the same tests and migrations on MySQL, first create a **disposable**
database on the server in `LOCAL_DATABASE_URL`. It must have a different name
from the application database, end in `_test`, and grant the configured account
permission to create and alter tables. Then, in the `django` Conda environment:

```bash
MYCELIUM_TEST_DB_NAME=fraserlo_metachrysalis_test make test-mysql
```

The test runner reuses and retains that database, but runs migrations and
modifies its contents; never use a database containing data you need to keep.
It does not test Megachart. Do not put database credentials in the command.

MySQL/MariaDB application and test connections enable strict SQL mode for the
session while preserving other configured modes; the server-wide configuration
is unchanged. Invalid writes that were previously coerced may now fail. A
database URL containing `init_command` is rejected rather than overwritten.
Restart the application to apply the setting to existing connections.

The Commons uniqueness migration requires Django 5.2 or newer. Before applying
it to an existing database, back up the database and stop writes during the
migration. It refuses to proceed if duplicate pending applications or invites
exist; resolve those records deliberately and retry. The migration does not
delete historical records. MySQL/MariaDB schema changes may not be transactional,
so investigate a failed migration before retrying.

- Local development uses Django's development server and the configured database
- Django REST Framework for API endpoints
- Tailwind CSS for styling
- JWT authentication for API security

## Contributing

1. Create a new branch for your feature
2. Make your changes
3. Run tests
4. Submit a pull request

## License

[TBD]
