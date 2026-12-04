## Summary

- **Changes**
- **Background and purpose**

## Change type

- [ ] New feature
- [ ] Bug fix
- [ ] Refactoring
- [ ] Dependency update
- [ ] Documentation update

## Security impact

- [ ] Affects authentication or authorization
- [ ] Affects input validation
- [ ] Affects a public API
- [ ] Affects secrets or configuration values
- [ ] Adds or updates dependencies
- [ ] None of the above

## Manual security review with Codex

- [ ] Requested a manual Codex review
- [ ] Addressed the findings or explained in a comment why changes were unnecessary
- [ ] Resolved all High and Critical findings

### Review request template

```text
Review this pull request for security issues.
Cover authentication, authorization, input validation, XSS, SQL injection, SSRF, secret exposure, and dependency changes.
List findings by severity. For each finding, briefly include the file and line number, evidence, suggested fix, and tests needed.
Prioritize the changes in the diff.
PR: <PR URL>
```

## CI and tests

- [ ] Semgrep passed
- [ ] Trivy passed
- [ ] Existing CI checks passed (lint, test, and build)

## Verification

- [ ] Verified the changes locally
- [ ] Checked for breaking changes
- [ ] Updated the relevant documentation
