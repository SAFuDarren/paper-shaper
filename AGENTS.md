# Developing PaperShaper

Start with the [GitHub issues](https://github.com/SAFuDarren/paper-shaper/issues) and the [contributor workflow](CONTRIBUTING.md). Use the original issue for scope, acceptance, and handoff. The issue links its PR and tested commit.

- The installed skill starts at [SKILL.md](SKILL.md). The [controller](scripts/framework.py) and [state checks](scripts/workflow_state.py) own deterministic workflow behavior. [Stage](config/stages.json) and [capability](config/capabilities.json) contracts live in configuration.
- Follow the [validation](docs/validation.md) and [environment](docs/environment.md) guides for existing checks. Use synthetic inputs for public examples, tests, and review evidence. Keep real research material, personal configuration, and machine details out of the repository and public GitHub records. The contributor guide gives the publication preflight and installed-skill smoke test.
