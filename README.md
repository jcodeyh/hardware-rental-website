# Hardware rental website

The web application for the Hardware-as-a-Service class project (APAD, UT IT & Management). Agencies create projects, reserve and check out hardware, and compare prices against government procurement data.

We are the front-end team. Accounts, projects and hardware inventory are microservices owned by the User, Project and Hardware teams; this repository is the application that people use and the layer that calls those services.

Live site: https://hardware-rental.wonderfulsky-6d5c5842.westus.azurecontainerapps.io

## Services

| Directory | Service | Stack |
|---|---|---|
| [gateway/](gateway/) | API gateway, the only public entry point | NGINX |
| [client/](client/) | Web pages | React, Vite, served by NGINX |
| [bff/](bff/) | Session and gRPC calls to the three teams' services | Python, FastAPI, gRPC |
| [dataservice/](dataservice/) | Procurement dashboard API over Azure SQL | Python, Flask |
| [data-pipeline/](data-pipeline/) | Weekly load of procurement data | Azure Data Factory, SQL |
| [infra/](infra/) | Azure Container Apps definition and deploy script | YAML, Azure CLI |

Each service has its own Dockerfile and tests. [docker-compose.yml](docker-compose.yml) runs the four containers locally, and [.github/workflows/ci.yml](.github/workflows/ci.yml) tests, builds and deploys them.

## Run locally

```bash
cp bff/.env.example bff/.env      # then set SESSION_SECRET and HARDWARE_TEAM_CODE
docker compose up --build
```

Open http://localhost:8080.

## Documentation

- [docs/architecture.md](docs/architecture.md): decomposition, diagrams, gateway, APIs, cloud resources, configuration, deployment
- [docs/video-guide.md](docs/video-guide.md): running order and repository map for the final video
- [data-pipeline/README.md](data-pipeline/README.md): the data pipeline
- [infra/README.md](infra/README.md): Container App configuration and secrets
