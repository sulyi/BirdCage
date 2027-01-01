# BirdCage

BirdCage is an on-demand, multi-tenant AI inference platform for AWS.

## Layout

- `infra/` - AWS CDK application and infrastructure stacks
- `src/birdcage/control_plane/` - authentication, health, and lifecycle services
- `src/birdcage/gateway/` - ECS/Fargate inference gateway
- `src/birdcage/worker/` - EC2 heartbeat and idle-monitoring scripts
- `src/birdcage/shared/` - shared lifecycle and tenant models
- `tests/` - unit and integration tests

## Development

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e ".[gateway,dev]"
pytest
ruff check .
```

AWS deployment commands are provided after the CDK stacks are implemented.