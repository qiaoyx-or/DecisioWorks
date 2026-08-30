# Operations and Validation

## Deployment Checks

After deployment, verify the operating system, Python version, and runtime-component versions, then check license status, standardized data-interface status, scenario configuration, Web health APIs, and log directories. Store licenses, customer data, and program packages separately with restricted access.

## Runtime Validation

Run an included scenario first to confirm the environment, authorization, modeling, solving, and result-analysis chain. Then use limited customer data to check business semantics, rules, objectives, and results. Review both aggregate indicators and key-object details rather than relying on a single score.

## Upgrade and Rollback

Before upgrading, back up customer data, recipes, and configuration, and record the current version and license information. After upgrading, run health checks and an included scenario before reviewing result differences. If results or interfaces are unexpected, stop plan release and roll back to a validated version.

## Diagnostic Information

A license-request JSON file may be sent to the authorized license issuer for signing, as described in the root `QUICK_START.md`. External issue reports should otherwise contain only error codes, diagnostic IDs, sanitized logs, and minimal reproduction steps. Do not send `license.rkey`, customer databases, private keys, or unsanitized logs through public issue trackers. See the root `SUPPORT.md` for the support process.
