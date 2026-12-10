# Google sign-in setup

Google sign-in is optional and remains disabled until the server is configured.

## 1. Create the OAuth client

1. Open Google Cloud Console: https://console.cloud.google.com/
2. Select or create a project.
3. Configure the OAuth consent screen and publish/test it as appropriate for your users.
4. Create an OAuth 2.0 Client ID with application type **Web application**.
5. Add the exact deployed dashboard origin to **Authorized JavaScript origins**. For the current GitHub Pages dashboard, use:
   `https://stevennpllk-crypto.github.io`
   Add any custom domain separately if the dashboard uses one.
6. Copy the Client ID. Do not put a client secret in browser code.

## 2. Configure the private API server

Set this server environment variable:

```env
GOOGLE_OAUTH_CLIENT_ID=your-web-client-id.apps.googleusercontent.com
```

For the current GitHub Pages deployment, authorize the exact origin `https://stevennpllk-crypto.github.io` in Google Cloud. Do not add a wildcard origin. If a custom domain is introduced, add that exact HTTPS origin as a separate authorized JavaScript origin.

Restart the private API server after changing the environment. The dashboard reads `/api/auth/config` and renders the official Google Identity Services account chooser only when Google sign-in is enabled.

## 3. Verify the deployment

- Open the account dialog on the deployed dashboard.
- Confirm the Google account chooser is visible.
- Select a Google account and confirm the private API returns a JASSIM session.
- Confirm a first-time verified account is created automatically and later sign-ins resolve to the same account.
- Test with an unverified email, a wrong OAuth client ID, and an expired credential; all must be rejected.
- Confirm `/api/auth/config` returns `google_enabled: true` and the configured public client ID.
- Confirm the account chooser is hidden/disabled again when the environment variable is removed.

## Security notes

- The browser sends the Google ID token to the private API; the API verifies it with Google's token-info endpoint and checks audience, issuer, expiration, and verified email before issuing a JASSIM session.
- Keep the OAuth client ID in server configuration for a single source of truth. It is an identifier, not a secret.
- Never add a Google client secret, private API token, or JASSIM session secret to dashboard JavaScript or a public repository.
- Use HTTPS for the dashboard and API in production.
- Account linking to an existing email is permitted only when Google reports that email as verified.
