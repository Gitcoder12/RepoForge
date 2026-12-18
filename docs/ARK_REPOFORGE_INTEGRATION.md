# ARK ↔ RepoForge experiment scaffolding

RepoForge can generate a create-only pytest scaffold from an ARK experiment JSON manifest:

```bash
repoforge scaffold-ark-experiment docs/experiment-spec.json --output-dir tests/generated
```

The generator validates identifiers, sorts and deduplicates scenario/metric names, refuses to overwrite an existing file, and never executes generated code. Scenario execution tests remain explicit skipped placeholders until a reviewed ARK adapter is connected. Generated tests must be reviewed and run in a trusted, isolated environment.
