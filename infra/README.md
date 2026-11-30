# Azure Container Apps configuration

`containerapp.yaml` is the definition of the `hardware-rental` Container App: one app, four containers (`gateway`, `client`, `bff`, `dataservice`), public ingress on the gateway only, scale 0 to 1.

Every setting is an environment variable. Non-secret values are written in the YAML. Secrets are Container App secrets, referenced with `secretRef`, and their values are supplied at deploy time:

| Variable | Used for |
|---|---|
| `AZURE_SUBSCRIPTION_ID` | Resource id of the Container Apps environment |
| `IMAGE_TAG` | Image tag to run, normally a commit SHA from `main` |
| `SESSION_SECRET` | Signs the BFF session cookie |
| `HARDWARE_TEAM_CODE` | Our team code for the Hardware team's gRPC API |
| `GHCR_TOKEN` | Read token for pulling images from ghcr.io |

```bash
az login
export AZURE_SUBSCRIPTION_ID=... IMAGE_TAG=... SESSION_SECRET=... HARDWARE_TEAM_CODE=... GHCR_TOKEN=...
./deploy.sh render    # print the YAML with values filled in
./deploy.sh apply     # create the app, or update it if it exists
./deploy.sh status    # active revision and replica count
./deploy.sh logs bff  # recent logs of one container
```

Day to day, nobody runs `apply`: the `deploy` job in `.github/workflows/ci.yml` updates the four images on every push to `main`. This folder is for rebuilding the app from nothing and for reviewing configuration changes in a pull request.
