# GitHub Actions deployment to a private Linux host

The workflow `.github/workflows/deploy-production.yml` is a **manual** deployment path. It does not provision a server, create DNS, generate credentials, or run automatically on pushes. GitHub only makes a `workflow_dispatch` workflow available after its workflow file exists on the repository's default branch. Therefore, merge the reviewed PR first; then select `astra-core-foundation` as the deployment ref. The workflow refuses to run from any other ref.

## Host requirements

- An always-on Linux host with Docker Engine, the Docker Compose v2 plugin, and rsync.
- A DNS A/AAAA record for the chosen JASSIM hostname pointing to that host.
- Inbound TCP ports 80 and 443 available to Caddy; UDP 443 is optional for HTTP/3.
- Enough RAM, disk and (optionally) NVIDIA GPU resources for the chosen Ollama model. The default 0.5B model is a lightweight smoke-test baseline, not the final high-capability configuration.
- A dedicated SSH deployment account that can use Docker without an interactive password prompt.

## Prepare the host once

1. Install Docker Engine, the Compose v2 plugin, and rsync.
2. Create a dedicated deployment account and SSH key. Add the key's public half to that account's `authorized_keys`.
3. As a host administrator, create the deployment directory and give it to that account, for example: `sudo install -d -o DEPLOY_USER -g DEPLOY_USER -m 750 /opt/jassim-ai`. Replace `DEPLOY_USER` with the actual account name.
4. Obtain the server's SSH host-key fingerprint through a trusted channel. Store the exact known-hosts line in GitHub; do not use an unverified `ssh-keyscan` result as trust.
5. Create `/opt/jassim-ai/.env.production` privately from `.env.production.example`. Generate distinct long random values for `JASSIM_API_TOKEN` and `POSTGRES_PASSWORD`; set `JASSIM_DOMAIN` and `JASSIM_CORS_ORIGIN` to the actual public values. Make the file readable only by the deployment account (for example mode `600`). Never commit this file.
6. Ensure the deployment account can run `docker compose` without an interactive password prompt. Membership in the Docker group is effectively root-level access; use a dedicated trusted host and account.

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

1. Merge the reviewed PR containing the workflow into the repository's default branch.
2. Open GitHub Actions and select **Deploy JASSIM to private Linux host**.
3. Select branch `astra-core-foundation`.
4. Run the workflow and inspect every step.

The workflow transfers the reviewed branch to `/opt/jassim-ai`, preserves the host's `.env.production` and data directory, validates the merged Compose configuration, starts PostgreSQL/Ollama/API/Caddy, and waits up to five minutes for the private model readiness endpoint. It fails rather than reporting success when readiness is not reached.

The workflow manages the contents of `/opt/jassim-ai` using rsync delete semantics. Keep personal files and backups outside that directory. Docker named volumes hold database and model data; the workflow does not delete those volumes.

The workflow does not enable the optional Astra workers. Worker enrollment and explicit opt-in startup remain separate steps in [PRODUCTION-OPERATIONS.md](PRODUCTION-OPERATIONS.md).

## Operational boundaries

- A successful SSH transfer or Docker Compose start is not proof of model quality or GPU acceleration. Check the host's GPU telemetry and perform an authenticated chat generation after deployment.
- Do not expose PostgreSQL or the API's internal port publicly; Caddy is the public HTTPS entry point.
- Keep backups and verify restore procedures before upgrades.
- The workflow is not a substitute for a trusted host, firewall, patching, monitoring, or an operator-approved rollback plan.
