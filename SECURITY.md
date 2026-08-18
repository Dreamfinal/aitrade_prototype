# Security and privacy

Do not report or commit real credentials in an issue, pull request, test fixture, screenshot, log, YAML, CSV, notebook, or example command.

## Local secrets

Use environment variables loaded outside git:

- `MT5_TERMINAL_PATH`
- `MT5_LOGIN`
- `MT5_PASSWORD`
- `MT5_SERVER`
- any API key or notification token added later

Prefer attaching to a locally running MT5 terminal that is already authenticated. Keep `.env` files untracked.

## If a secret is exposed

1. Revoke or rotate it immediately at the broker/provider.
2. Remove it from the working tree and git history.
3. Audit logs and account activity.
4. Add a regression check or ignore rule that prevents recurrence.

Treat account IDs, balances, private IP addresses, local usernames and broker-specific trade journals as personal data even when they are not passwords.

