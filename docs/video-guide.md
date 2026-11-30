# Video guide

Notes for whoever prepares the 10 to 15 minute final video. Read [architecture.md](architecture.md) first; this file tells you what to show, in what order, and where it lives in the repository.

## What the assignment asks for

The video must demonstrate four things:

1. Architecture overview
2. Live system walkthrough
3. An error-handling scenario
4. Reflection: what improved with microservices compared with the monolith

We are the UI team. The rubric for UI teams is: architecture description, UI implementation using the assigned microservices, cloud deployment (containers, gateway, database, observability), and a demo of how the microservices were adopted. Every segment below maps to one of those.

## Facts to have at hand

| | |
|---|---|
| Live site | https://hardware-rental.wonderfulsky-6d5c5842.westus.azurecontainerapps.io |
| Demo login | Ask the team for the current demo account. Accounts now live in the User team's service. |
| Azure | Resource group `Data_Management`, Container App `hardware-rental`, environment `hardware-rental-env`, West US |
| Database | Azure SQL server `haas-govdata-westus`, database `govdata` |
| Pipeline | `.github/workflows/ci.yml`, GitHub Actions tab of the repository |
| Naming | Call the other teams the User team, the Project team and the Hardware team. Do not use people's names. |

Warm the site up before recording. The app scales to zero and the database pauses when idle, so the first request can take up to a minute. Open `/dashboard` and one project page two minutes before you start.

## Suggested running order

| Minutes | Segment | Rubric item |
|---|---|---|
| 0:00 to 1:00 | Introduction: who we are, what the app does | |
| 1:00 to 4:30 | Architecture overview | Architecture description |
| 4:30 to 9:00 | Live walkthrough | UI implementation, microservice adoption |
| 9:00 to 11:00 | Cloud deployment and CI/CD | Cloud deployment |
| 11:00 to 13:00 | Error-handling scenario | Error handling |
| 13:00 to 14:30 | Reflection | Reflection |

### 1. Introduction (1 minute)

One sentence each: the product (agencies rent hardware for projects and see what governments pay for it), our role (the web application, built on three other teams' microservices), and what the video covers.

### 2. Architecture overview (3.5 minutes)

Show the diagrams in [architecture.md](architecture.md) in this order.

1. **System context** (section 2). One box for our application, the three teams' services around it, the open data portals feeding the dashboard.
2. **Containers** (section 3). Four containers and one database. Say what each one is for in one sentence:
   - `gateway`: the only public door, routes by path
   - `client`: the React pages
   - `bff`: holds the login session and talks gRPC to the three teams
   - `dataservice`: reads our own Azure SQL database
3. **Gateway routing table** (section 4). `/` to the client, `/api/app` to the BFF, `/api/data` to the dataservice after a session check.
4. **Data ownership** (section 1). We never read another team's database. The only database we own is `govdata`.

Then open the code for 30 seconds each, to prove the diagram is real:

| Show | File | Point to |
|---|---|---|
| Gateway routes | `gateway/templates/default.conf.template` | The three `location` blocks and `auth_request` |
| A team's contract | `bff/proto/upstream/hardware.proto` | The `service HardwareService` block |
| Our call to it | `bff/app/modules/hardware/grpc_client.py` | One method, such as `CreateCheckout` |
| The browser-facing route | `bff/app/http_api.py` | `POST /hardware/check-out` |
| The page that uses it | `client/src/pages/ProjectPage.jsx` | The check-out handler |

That chain, read bottom to top, is one click travelling from the page to another team's service.

### 3. Live walkthrough (4.5 minutes)

Keep the browser's network tab open so the `/api/app/...` and `/api/data/...` calls are visible. Name the team behind each step as you do it.

| Step | What to do | Which service answers |
|---|---|---|
| Sign up or log in | `/login`. If the account has 2FA, enter the code. | User team (`users.v1` `Login`, `VerifyTwoFactor`) |
| Project list | Landing page shows the user's projects | Project team (`SearchProjects`) |
| Create a project | "Add project", pick hardware and an allocation | Project team (`CreateProject`), then Hardware team (`AllocateHardware`) |
| Join a project | "Join project" with an existing id | Project team (`JoinProject`) |
| Open a project | Click a card | Project team (`GetProject`) and Hardware team (`ListAllocations`) |
| Check out and check in | On the project page | Hardware team (`CreateCheckout`, `ReturnCheckout`) |
| Dashboard | `/dashboard`: pick a government and a date range, then the budget panel | Our dataservice and Azure SQL |
| Hardware I've used | Dashboard filter chip | Hardware team (`ListCheckouts`) joined with our data |
| Log out | Navbar | Session cleared in the BFF |

If a step is slow, say why: the other team's service is waking from scale to zero. That is itself a microservices talking point.

### 4. Cloud deployment and CI/CD (2 minutes)

| Show | Where | Say |
|---|---|---|
| Four containers in one app | Azure portal, Container App `hardware-rental`, Containers page; or `./infra/deploy.sh status` | Four images, one public entry point |
| Configuration | `infra/containerapp.yaml` | Every setting is an environment variable; secrets are referenced by name, never stored in the repository |
| Cloud database | Azure portal, SQL database `govdata` | Serverless, no password: the app's managed identity gets a token |
| Data pipeline | Azure portal, Data Factory `adf-haas-govdata`, Monitor page | Loads procurement data every Monday |
| Pipeline | GitHub Actions, the latest run on `main` | Four test jobs, four image builds, deploy, wait for the revision, smoke test |
| Monitoring dashboard | Azure portal, environment `hardware-rental-env`, Monitoring, Dashboards with Grafana, "Container App View" | One page: revision, replica limits, CPU and memory over time. Make a few requests first so the charts move. |
| Logs | Container App `hardware-rental`, Log stream; or `./infra/deploy.sh logs bff` | Each container logs to stdout; show a request you just made. Logs are a live stream, not stored. |
| Local development | `docker-compose.yml` | The same four containers on a laptop |

### 5. Error-handling scenario (2 minutes)

Pick two or three. None of them needs another team to break anything. The first four were checked against the live site on 2026-11-30; try the fifth before recording.

| Scenario | How to trigger | Expected result | Where it is handled |
|---|---|---|---|
| Dashboard data without a login | Logged out: `curl -i <site>/api/data/governments` | `401 {"success":false,"message":"Please log in"}` | Gateway `auth_request` |
| Unknown API route | `curl -i <site>/api/nope` | `404 {"success":false,"message":"Unknown API route."}` | Gateway |
| Invalid input | Sign up with a two-letter username | `422` naming the field: `username: String should match pattern ...` | BFF request models |
| Wrong password | Log in with a wrong password | `401 {"error":"Invalid username or password."}`, shown under the form | User team's error passed through by the BFF |
| Business rule from another team | Check out more units than the project has allocated | The Hardware team's message is shown on the page; nothing else breaks | `_grpc_error` in `bff/app/http_api.py` |
| A service that is down | Show the code and the test, not a live outage | `503` JSON, UI shows "The service is starting or unavailable" | `@service_down` in the gateway; `test_bff_down_gives_json_service_down` in `gateway/tests/test_gateway.py` |
| Partial failure | Explain from code | A project page still loads when the Hardware service is down, without its hardware list | `_project_hardware` in `bff/app/http_api.py` |

The strongest single story: "one team's service being down gives the user a clear message on one panel, and the rest of the site keeps working." Show the gRPC-to-HTTP status table in `_grpc_error`, then the gateway test that proves the 503 path.

### 6. Reflection (1.5 minutes)

Honest points, with the evidence for each.

What improved:

- **Teams work in parallel.** Each team changed its own service and database; we only changed an adapter. Example: the Hardware team replaced REST with gRPC and the Project team moved to gRPC, and each change stayed inside one folder under `bff/app/modules/`.
- **Contracts are explicit.** The `.proto` files are the agreement. CI fails if our generated code drifts from them.
- **Failures are contained.** A slow or broken service produces a 503 or 504 on one feature, not a crashed site.
- **Small deployable pieces.** Four images, each with its own tests; a UI change does not rebuild Python.
- **No shared database, no shared password.** Our database is reached with a managed identity.

What got harder:

- **Latency and cold starts.** Several services scale to zero; a first request can take a minute.
- **Coordination.** A contract change by one team needs a matching change by us; ids and field names differed between teams (for example the org prefix on hardware project ids).
- **Operations.** More places to look when something fails: gateway, BFF, the team's service.
- **One trade-off we made.** Our four containers run in one Container App and release together, to keep one public entry point and one bill. Splitting them into separate apps is the next step if they need to scale separately.

## Map of the repository

| Path | What it is |
|---|---|
| `gateway/` | NGINX gateway image and route tests |
| `client/` | React app, its NGINX config and tests |
| `bff/app/http_api.py` | HTTP routes the browser calls |
| `bff/app/grpc_server.py`, `bff/app/serve.py` | Start-up: internal gRPC server plus the HTTP server |
| `bff/app/modules/<team>/` | One adapter per team: `grpc_client.py` calls them, `grpc_service.py` is our side |
| `bff/proto/` | Our contracts; `bff/proto/upstream/` holds the other teams' contracts unchanged |
| `dataservice/` | Flask API over Azure SQL |
| `data-pipeline/` | Data Factory pipeline and SQL schema |
| `infra/` | Container App definition and deploy script |
| `.github/workflows/ci.yml` | Test, build, deploy |
| `docker-compose.yml` | Local run of the four containers |
| `docs/architecture.md` | The architecture document |

## Checklist before recording

- [ ] Site warmed up; demo account works, including the 2FA code if enabled
- [ ] A project exists with hardware allocated, so check-out works first time
- [ ] A fresh project id chosen for the create step
- [ ] Azure portal tabs open: Container App, Grafana dashboard, SQL database, Data Factory
- [ ] GitHub Actions tab open on a green run of `main`
- [ ] Terminal ready with `az login` done, for `./infra/deploy.sh status` and `logs`
- [ ] Diagrams from `docs/architecture.md` rendered (GitHub renders them) or exported into the slides
