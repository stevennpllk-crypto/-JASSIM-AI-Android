# GitHub Actions deployment to a private Linux host

The workflow `.github/workflows/deploy-production.yml` is a **manual** deployment path. It does not provision a server, create DNS, generate credentials, or run automatically on pushes. It only accepts the `astra-core-foundation` branch.

## Host requirements

- An always-on Linux host with Docker Engine and the Docker Compose v2 plugin.
- A DNS A/AAAA record for the chosen JASSIM hostname pointing to that host.
- Inbound TCP ports 80 and 443 available to Caddy; UDP 443 is optional for HTTP/3.
- Enough RAM, disk and (optionally) NVIDIA GPU resources for the chosen Ollama model. The default 0.5B model is a lightweight smoke-test baseline, not the final high-capability configuration.
- A deployment SSH account allowed to use Docker and create `/opt/jassim-ai`.

## Prepare the host once

1. Install Docker Engine, the Compose v2 plugin, and rsync.
2. Create an SSH key dedicated to GitHub Actions. Add its public key to the deployment account's `authorized_keys`.
3. Obtain the server's SSH host-key fingerprint through a trusted channel. Store the exact known-hosts line in GitHub; do not use an unverified `ssh-keyscan` result as trust.
4. Create `/opt/jassim-ai/.env.production` privately from `.env.production.example`. Generate distinct long random values for `JASSIM_API_TOKEN` and `POSTGRES_PASSWORD`; set `JASSIM_DOMAIN` and `JASSIM_CORS_ORIGIN` to the actual public values. Never commit this file.
5. Ensure the deployment account can run `docker compose` without an interactive password prompt.

## Configure GitHub

Create a GitHub Environment named `production` and add these **environment secrets**:

- `DEPLOY_HOST`: server hostname or IP address.
- `DEPLOY_USER`: SSH deployment username.
- `DEPLOY_SSH_KEY`: private key matching the public key installed on the host.
- `DEPLOY_KNOWN_HOSTS`: trusted known-hosts line for the server.

Optional environment variable:

- `DEPLOY_PORT`: SSH port; defaults to `22`.

Use environment protection rules or required reviewers if available on the repository plan.

## Run a deployment

1. Open GitHub Actions in the repository.
2. Select **Deploy JASSIM to private Linux host**.
3. Select branch `astra-core-foundation`.
4. Run the workflow and inspect every step.

The workflow transfers the reviewed branch to `/opt/jassim-ai`, preserves the host's `.env.production` and data directory, validates the merged Compose configuration, starts PostgreSQL/Ollama/API/Caddy, and waits up to five minutes for the private model readiness endpoint. It fails rather than reporting success when readiness is not reached.

The workflow does not enable the optional Astra workers. Worker enrollment and explicit opt-in startup remain separate steps in [PRODUCTION-OPERATIONS.md](PRODUCTION-OPERATIONS.md).

## Operational boundaries

- A successful SSH transfer or Docker Compose start is not proof of model quality or GPU acceleration. Check the host's GPU telemetry and perform an authenticated chat generation after deployment.
- Do not expose PostgreSQL or the API's internal port publicly; Caddy is the public HTTPS entry point.
- Keep backups and verify restore procedures before upgrades.
- The workflow is not a substitute for a trusted host, firewall, patching, monitoring, or an operator-approved rollback plan.
