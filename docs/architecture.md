# Cloud-native architecture

This is the architecture document for the front-end (UI) team of the Hardware-as-a-Service project. We build the web application that people use, and we consume the microservices built by the User, Project and Hardware teams.

Live site: https://hardware-rental.wonderfulsky-6d5c5842.westus.azurecontainerapps.io

## 1. Decomposition rationale

The first version of this project was one Flask application with one MongoDB database. Login, projects, hardware and the HTML all lived in the same process, so every change redeployed everything and every team edited the same code.

The class split that monolith into bounded contexts, each owned by one team with its own database:

| Bounded context | Owner | Owns | We reach it by |
|---|---|---|---|
| Users and authentication | User team | Accounts, passwords, 2FA, access tokens, vendor watchlist | gRPC `users.v1`, `vendors.v1` |
| Projects | Project team | Project metadata, membership, budget lookups | gRPC `projects.v1` (REST fallback) |
| Resource inventory | Hardware team | Hardware sets, capacity, allocations, check-outs | gRPC `hardware.v1` |
| Web experience | Us | Pages, session, API composition, procurement dashboard | Browser over HTTPS |

Our own context is split into four containers, each with one job:

| Container | Job | Why it is separate |
|---|---|---|
| `gateway` | NGINX. The only public entry point. Routes by path, checks the session for dashboard data, turns upstream failures into JSON. | Routing and access rules change without touching application code. |
| `client` | React single-page app, served as static files by NGINX. | UI work ships without rebuilding any Python. |
| `bff` | Back end for the front end (FastAPI + gRPC). Holds the session, calls the three teams' services, and returns one JSON shape to the browser. | The browser cannot speak gRPC, and the three teams use different ids, field names and error formats. One place absorbs that. |
| `dataservice` | Flask API over our own Azure SQL database of government procurement data. | It is the only code that touches our database, so the data model can change behind a small API. |

Data ownership: we never read another team's database. The only database we own is Azure SQL `govdata`, and only `dataservice` (read) and Azure Data Factory (write) touch it.

## 2. System context

Who uses the system and what it depends on. The whole application is one box.

```mermaid
flowchart LR
    user([Agency staff<br/>web browser])
    haas[HaaS web application<br/>front-end team]
    users[User service<br/>User team]
    projects[Project service<br/>Project team]
    hardware[Hardware inventory service<br/>Hardware team]
    socrata[Open data portals<br/>Austin, Dallas, Texas]
    ghcr[GitHub<br/>Actions and container registry]

    user -->|HTTPS| haas
    haas -->|gRPC: login, 2FA, vendors| users
    haas -->|gRPC: projects, membership| projects
    haas -->|gRPC: inventory, check-out, check-in| hardware
    socrata -->|REST, weekly load| haas
    ghcr -->|images, deploy| haas
```

## 3. Containers

What runs inside the box, and the protocol on every connection.

```mermaid
flowchart TB
    browser([Browser])

    subgraph aca[Azure Container App: hardware-rental]
        gateway[gateway<br/>NGINX :8080]
        client[client<br/>React + NGINX :3000]
        bff[bff<br/>FastAPI :8002<br/>internal gRPC :50051]
        data[dataservice<br/>Flask + gunicorn :8000]
    end

    sql[(Azure SQL<br/>govdata)]
    adf[Azure Data Factory<br/>weekly pipeline]
    users[User team<br/>users.v1, vendors.v1]
    projects[Project team<br/>projects.v1]
    hardware[Hardware team<br/>hardware.v1]
    portals[Open data portals]

    browser -->|HTTPS| gateway
    gateway -->|"/" HTTP| client
    gateway -->|"/api/app/*" HTTP| bff
    gateway -->|"/api/data/*" HTTP, session checked| data
    bff -->|gRPC + TLS| users
    bff -->|gRPC| projects
    bff -->|gRPC + TLS| hardware
    data -->|ODBC, managed identity| sql
    adf -->|merge| sql
    portals -->|REST| adf
```

Inside the BFF there are two layers. The HTTP layer ([bff/app/http_api.py](../bff/app/http_api.py)) validates input and holds the session. It calls the BFF's own gRPC services on `127.0.0.1:50051`. `ProjectsService` ([bff/proto/projects.proto](../bff/proto/projects.proto)) translates to the Projects team's gRPC or REST API. `HardwareService`, `AuthService` and `OpsService` ([bff/proto/hardware.proto](../bff/proto/hardware.proto)) serve the Hardware team's contract as is and forward every call, adding our team credentials. Website-only views that need several Hardware calls (a project's reserved hardware, a user's hardware, check-in across several checkouts) are composed in [bff/app/modules/hardware/website.py](../bff/app/modules/hardware/website.py). The gRPC layer is the stable contract; the HTTP layer exists because browsers need JSON.

```mermaid
flowchart LR
    http[HTTP bridge<br/>http_api.py] -->|gRPC, loopback| svc[ProjectsService<br/>HardwareService]
    svc --> pc[Projects client<br/>gRPC or REST]
    svc --> hc[Hardware client<br/>gRPC]
    http --> uc[Users client<br/>gRPC]
    http --> vc[Vendors client<br/>gRPC]
```

## 4. API gateway

[gateway/templates/default.conf.template](../gateway/templates/default.conf.template) is the whole gateway. Upstream addresses come from environment variables, so the same image runs in docker-compose and in Azure.

| Path | Goes to | Rule |
|---|---|---|
| `/healthz` | gateway itself | Always 200 |
| `/api/app/*` | `bff` | Prefix stripped. The BFF decides who is logged in. |
| `/api/data/*` | `dataservice` | NGINX first asks the BFF `/auth/me` (`auth_request`). No session: 401 JSON. |
| `/api/*` (anything else) | nobody | 404 JSON |
| `/*` | `client` | The React app |

When an upstream is down or still starting, the gateway returns `503 {"success": false, "message": "The service is starting or unavailable. Try again in a minute."}` instead of an HTML error page, so the UI can show the message.

Because the browser only ever talks to one origin, the session cookie needs no cross-site settings and there is no CORS configuration anywhere.

### Service discovery

| Where | How one service finds another |
|---|---|
| docker-compose | Docker's DNS: `http://client:3000`, `http://bff:8002`, `http://dataservice:8000` |
| Azure | The four containers share one Container App, so they share `localhost`: `http://127.0.0.1:3000`, `:8002`, `:8000`. Container Apps gives the app one stable public name and routes it to the gateway. |
| Other teams' services | Each team publishes a stable Container Apps hostname. We store them as environment variables (`USERS_GRPC_TARGET`, `PROJECTS_GRPC_TARGET`, `HARDWARE_GRPC_TARGET`, `VENDORS_GRPC_TARGET`). |

The gateway resolves upstream names per request, not at start-up, so it starts even when a backend is not up yet.

## 5. APIs

### 5.1 HTTP API for the browser (BFF, behind `/api/app`)

| Method and path | Purpose | Calls |
|---|---|---|
| `POST /auth/signup` | Create an account | Users `Register` |
| `POST /auth/login` | Username and password | Users `Login` |
| `POST /auth/2fa/setup`, `POST /auth/2fa/verify` | Enrol and verify the second factor | Users `SetupTwoFactor`, `EnableTwoFactor`, `VerifyTwoFactor` |
| `POST /auth/logout`, `GET /auth/me` | End the session; who am I | Session only |
| `POST /projects` | Create a project and reserve hardware | Projects `CreateProject`, Hardware `AllocateHardware` |
| `POST /projects/join`, `POST /projects/leave` | Membership | Projects `JoinProject`, `LeaveProject` |
| `GET /projects`, `GET /projects/mine`, `GET /projects/{id}` | Search, my projects, detail with hardware | Projects `SearchProjects`, `GetProject`; Hardware `ListAllocations` |
| `GET /hardware` | Inventory | Hardware `ListHardware` |
| `POST /hardware/check-out`, `POST /hardware/check-in` | Borrow and return | Hardware `CreateCheckout`, `ReturnCheckout` |
| `GET /vendors`, `GET /vendors/{id}/records` | Vendor data for the user's agency | Vendors `ListVendors`, `GetVendorRecords` |
| `GET /dashboard/my-hardware` | Hardware the user has checked out | Hardware `ListCheckouts` |
| `POST /unit-price`, `POST /department-spend`, `POST /budget-context` | Budget lookups | Projects `GetUnitPrice`, `GetDepartmentSpend`, `GetBudgetContext` |
| `GET /healthz` | Liveness | none |

Errors are always `{"error": "<message>"}` with a meaningful status code.

### 5.2 HTTP API for the dashboard (dataservice, behind `/api/data`)

| Method and path | Purpose |
|---|---|
| `GET /governments` | Governments with record counts and date range |
| `GET /governments/{government}/summary` | Totals, top vendors and categories for a date range |
| `POST /governments/{government}/budget` | Price a list of items against that government's purchase history |
| `GET /healthz` | Liveness |

### 5.3 gRPC contracts

| Proto | Package | Owner | Role |
|---|---|---|---|
| [bff/proto/projects.proto](../bff/proto/projects.proto) | `projects.v1` | Project team | Served by the BFF and consumed from the Projects team (same contract) |
| [bff/proto/hardware.proto](../bff/proto/hardware.proto) | `hardware.v1` | Hardware team | Served by the BFF and consumed from the Hardware team (same contract) |
| [bff/proto/users.proto](../bff/proto/users.proto) | `users.v1` | User team | Consumed |
| [bff/proto/vendors.proto](../bff/proto/vendors.proto) | `vendors.v1` | User team | Consumed |

The other teams' files are copied in unchanged, and the BFF uses each one on both sides: it serves the contract to the HTTP bridge and calls the team's server with it. There is no separate `upstream/` copy, because two files with the same package would clash. CI regenerates the Python stubs from every `.proto` and fails if the committed stubs differ.

## 6. Error handling

A failure in one team's service must not take the whole site down.

| Failure | What the user sees | Where |
|---|---|---|
| A team's service is down or asleep | 503 with a readable message; the rest of the site keeps working | gRPC status mapped to HTTP in `_grpc_error`, [bff/app/http_api.py](../bff/app/http_api.py) |
| A team's service is slow | 504 after a per-service timeout (`*_TIMEOUT` settings) | BFF clients |
| Hardware service down while opening a project | The project still loads, without its hardware list | `_project_hardware` |
| Bad input | 422 naming the field | Pydantic models in the BFF |
| Not logged in | 401 from the BFF; 401 from the gateway for dashboard data | BFF session, gateway `auth_request` |
| BFF or dataservice not started yet | 503 JSON from the gateway | `@service_down` |
| Database paused (serverless) | The dataservice retries the connection for up to a minute | [dataservice/db.py](../dataservice/db.py) |
| A new revision fails to start | The old revision keeps serving and the deploy job fails | [.github/workflows/ci.yml](../.github/workflows/ci.yml) |

Check-out and check-in send a request id, so a retried request is not applied twice.

## 7. Cloud resources

Everything is in resource group `Data_Management`, region West US.

```mermaid
flowchart TB
    gh[GitHub Actions] -->|push images| ghcr[(ghcr.io)]
    gh -->|OIDC login, update images| app

    subgraph rg[Resource group: Data_Management]
        subgraph env[Container Apps environment: hardware-rental-env]
            app[Container App: hardware-rental<br/>4 containers, scale 0 to 1<br/>system-assigned identity]
        end
        id[Managed identity: hardware-rental-deploy<br/>federated to the main branch]
        sqlsrv[SQL server: haas-govdata-westus]
        db[(Database: govdata<br/>serverless, auto-pause)]
        adf[Data Factory: adf-haas-govdata<br/>weekly trigger]
    end

    ghcr -->|pull| app
    id -.-> gh
    app -->|Entra token, no password| db
    sqlsrv --- db
    adf --> db
```

| Resource | Purpose |
|---|---|
| Container Apps environment `hardware-rental-env` | Hosts the app, provides ingress, TLS and scaling |
| Container App `hardware-rental` | The four containers. Public ingress on port 8080 (gateway). Scales to zero when idle. |
| Managed identity `hardware-rental-deploy` | Lets GitHub Actions deploy with OIDC. No stored Azure password. |
| Azure SQL `govdata` | Our cloud database. Serverless tier, pauses when idle. |
| Data Factory `adf-haas-govdata` | Loads procurement data every Monday 09:00 Central. See [data-pipeline/README.md](../data-pipeline/README.md). |
| GitHub Container Registry | Stores the four images, tagged with the commit SHA |

## 8. Configuration

Every setting is an environment variable. Nothing environment-specific is in an image.

| Service | Variables | Defined in |
|---|---|---|
| `gateway` | `CLIENT_UPSTREAM`, `SERVER_UPSTREAM`, `DATA_UPSTREAM` | [gateway/Dockerfile](../gateway/Dockerfile) defaults |
| `bff` | `*_GRPC_TARGET`, `*_GRPC_TLS`, `*_TIMEOUT`, `HARDWARE_TEAM`, `HARDWARE_TEAM_CODE`, `SESSION_SECRET`, `SESSION_COOKIE_SECURE` | [bff/app/core/config.py](../bff/app/core/config.py), example in [bff/.env.example](../bff/.env.example) |
| `dataservice` | `SQL_SERVER`, `SQL_DATABASE`, `ODBC_DRIVER` | [dataservice/db.py](../dataservice/db.py) |
| `client` | `VITE_API_BASE_URL`, `VITE_GATEWAY_BASE_URL` (build time, both default to same-origin) | [client/Dockerfile](../client/Dockerfile) |

In Azure the values live in [infra/containerapp.yaml](../infra/containerapp.yaml). Secrets (`session-secret`, `hardware-api-key`, the registry token) are Container App secrets referenced by name; their values are never in the repository. The database has no password at all: the app's managed identity gets a token.

## 9. CI/CD

[.github/workflows/ci.yml](../.github/workflows/ci.yml) runs on every push and pull request.

```mermaid
flowchart LR
    t1[dataservice<br/>lint + tests] --> img
    t2[bff<br/>lint + proto check + tests] --> img
    t3[frontend<br/>tests + build] --> img
    t4[gateway<br/>route tests] --> img
    img[Build 4 images<br/>push to ghcr.io on main] --> dep[Deploy to Container Apps<br/>main only]
    dep --> wait[Wait for the revision<br/>to be ready]
    wait --> smoke[Smoke test<br/>through the gateway]
```

Each service has its own test job and its own image, so a change to one service only rebuilds that image from cache. The deploy job fails if the new revision does not become ready, and the previous revision keeps serving.

## 10. Observability

All of this is in the Azure portal, with no extra resources to pay for.

| Signal | Where |
|---|---|
| Consolidated dashboard | Environment `hardware-rental-env` → Monitoring → **Dashboards with Grafana** → "Container App View". One page with the revision, replica limits, CPU and memory for `hardware-rental`, over a chosen time range. |
| Metrics | Container App `hardware-rental` → **Overview** shows CPU, memory, response time and network charts. Environment `hardware-rental-env` → Monitoring → **Metrics** builds custom charts. |
| Logs | Every container logs to stdout. Container App `hardware-rental` → Monitoring → **Log stream**, or `./infra/deploy.sh logs bff` (also `gateway`, `client`, `dataservice`). |
| Health | `/healthz` on the gateway, `/api/app/healthz` on the BFF, `/healthz` on the dataservice. The deploy job checks them after each release. |
| Revisions and replicas | `./infra/deploy.sh status`, or the Container App's Revisions page |
| Deploys | GitHub Actions run history: tests, image builds, deploy and smoke test per commit |
| Data freshness | Data Factory `adf-haas-govdata` → Monitor; `gov.source_state` records the last load per source |

Limit: logs are a live stream, not stored or searchable. Stored logs need a Log Analytics workspace attached to the environment, which requires the `Microsoft.OperationalInsights` provider to be registered on the subscription. There is no distributed tracing.

## 11. Deployment instructions

### Run locally

```bash
cp bff/.env.example bff/.env      # then set SESSION_SECRET and HARDWARE_TEAM_CODE
docker compose up --build
```

Open http://localhost:8080. Login, projects and hardware call the other teams' live services. The dashboard needs our Azure SQL database: set `AZURE_TENANT_ID`, `AZURE_CLIENT_ID` and `AZURE_CLIENT_SECRET` for an identity that can read it, or expect the dashboard panels to report that the data service is unavailable.

### Run the tests

```bash
cd bff && pip install -r requirements-dev.txt && python -m pytest
cd dataservice && pip install -r requirements.txt && pytest
cd client && npm ci && npm test
cd gateway && pip install pytest && python -m pytest tests   # needs nginx installed
```

### Deploy

Merging to `main` deploys. The pipeline builds the four images, pushes them to ghcr.io, updates the Container App and smoke-tests the result.

To create the app from nothing, or to change its configuration:

```bash
az login
export AZURE_SUBSCRIPTION_ID=... IMAGE_TAG=<commit sha> SESSION_SECRET=... HARDWARE_TEAM_CODE=... GHCR_TOKEN=...
./infra/deploy.sh apply
```

The database and the data pipeline are deployed separately with [data-pipeline/deploy.sh](../data-pipeline/deploy.sh).

## 12. Trade-offs we chose

- **One Container App, four containers.** The four images build and test independently, but they are released together as one revision. Separate Container Apps would let each scale and release alone; we chose one app so that only the gateway is public and the student subscription pays for one app that scales to zero.
- **Scale to zero.** The first request after an idle period takes up to a minute. The gateway and the UI say so instead of failing.
- **A BFF between the browser and the teams.** It adds one hop, and it means a change in a team's contract is fixed in one adapter, not in every page.
