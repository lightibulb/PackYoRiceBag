# Seeds

Reference templates ONLY (P0.2 D12 / P0.3 D12). Provisional values, explicit documented
loader, never auto-run in production, no real party data.

At P1.1c there are no seed templates. The first IAM user is created explicitly via the
audited bootstrap command, not via seeds:

    cd backend
    export PYRB_DATABASE__URL="postgresql+psycopg://pyrb:CHANGE_ME@127.0.0.1:5432/pyrb"
    python -m pyrb.modules.iam.bootstrap --login "owner@example.com" --name "Owner"

The command prompts for a password (or reads PYRB_BOOTSTRAP_PASSWORD) and is idempotent.
Roles and permission grants are P1.2 and will be seeded separately.
