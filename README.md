# GeoRisk Dashboard

Run the dashboard locally with Docker Compose.

## Prerequisites

- Start Docker Desktop.

## Start the services

```bash
docker compose up -d --build
```

## Verify the services

- Frontend at <http://localhost:3000>
- API health endpoint at <http://localhost:8000/health>

```bash
curl -sS http://localhost:8000/health
```

## View the logs

```bash
docker compose logs --tail=200 api
docker compose logs --tail=200 frontend
```

## Stop the services

```bash
docker compose down
```

## Security review

1. All pull requests must pass Semgrep, Trivy, and the existing CI checks in GitHub Actions.
2. Manual Codex review of the pull request diff is optional by default and required for high-risk changes.

### Manual Codex review

1. Open a pull request and fix any issues until CI passes.
2. Ask Codex for a review using the template below.
3. Address the findings and run CI again.
4. Confirm that all High and Critical findings are resolved before merging.

#### Review request template

```text
Review this pull request for security issues.
Cover authentication, authorization, input validation, XSS, SQL injection, SSRF, secret exposure, and dependency changes.
List findings by severity. For each finding, briefly include the file and line number, evidence, suggested fix, and tests needed.
Prioritize the changes in the diff.
PR: <PR URL>
```

### Review rules

1. Run Codex reviews manually. Keep API-key automation disabled for these reviews.
2. The required CI checks are Semgrep, Trivy, and the existing lint, test, and build checks for each language.
3. Always request a Codex review for high-risk changes involving authentication, public APIs, or dependency updates.
