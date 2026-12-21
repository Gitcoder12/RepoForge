# Security Policy

## Scope

RepoForge inspects repositories and provides safety-gated engineering assistance. Security reports are welcome for vulnerabilities in the canonical package, provider integrations, path handling, approval controls, repository metadata handling, or GitHub workflows.

RepoForge is not an operating-system sandbox. Do not treat application-level path checks or approval prompts as isolation for arbitrary untrusted code.

## Reporting a vulnerability

Please report suspected vulnerabilities privately through GitHub's **Security** tab using **Report a vulnerability** / a private security advisory, if that feature is enabled for this repository.

If private vulnerability reporting is unavailable, contact the repository owner through the contact options on the GitHub profile. Do not publish exploit details in a public issue before a fix or mitigation is available.

Include:
- affected commit, release, or file path;
- impact and threat assumptions;
- minimal reproduction steps or a proof of concept;
- whether the issue requires user approval, a dirty repository, or a specific configuration;
- any known mitigations.

Never include API keys, access tokens, private repository contents, or other secrets in a report.

## Response expectations

Reports will be reviewed as time and maintainer availability permit. No response or remediation SLA is promised. Please allow maintainers reasonable time to investigate and coordinate a fix before public disclosure.

## Safe testing

Only assess repositories and systems you own or have explicit permission to test. Use disposable repositories for mutation tests. Do not execute untrusted repository code on a sensitive host, and do not assume RepoForge's validation features provide OS-level isolation.
