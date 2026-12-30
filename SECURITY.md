# Security policy

## Scope and support

This repository is a development project; only the current default branch is maintained on a best-effort basis. There is no guaranteed response time or security certification.

Results are event counts, not incident diagnoses. Logs can contain credentials and identifiers; use sanitized fixtures. Timezone-naive timestamps are rejected in hourly mode; plain text counts markers anywhere on the line.

## Responsible disclosure

For suspected vulnerabilities, prefer the repository's [Security tab](https://github.com/0xCLUTCH404/CLUTCH-LogAnalyzer/security) if private vulnerability reporting is enabled. Otherwise contact [the maintainer](https://github.com/0xCLUTCH404) privately through a method you already have permission to use; do not post exploit details, credentials or personal data in a public issue. Include affected revision, impact, a minimal sanitized reproduction and suggested mitigation. Wait for coordination before public disclosure.

Only test systems and data you own or have explicit permission to assess.

## Studio preview boundaries

Session-local SQLite index, up to 64 MiB/200,000 events, result cap 20,000; no live collection or distributed indexing. Correlation is a signal, not a confirmed incident.

Review exports and use authorized data only. This preview has not undergone independent security assessment.
