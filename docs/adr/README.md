# Architecture decision records

Short records of decisions that shape the system, why they were made, and
what they cost. New decisions get the next number; superseded ones stay, with
a pointer to the one that replaced them.

| ADR | Decision | Status |
|---|---|---|
| [0001](0001-serverless-on-aws-mumbai.md) | Serverless on AWS in Mumbai | Accepted |
| [0002](0002-workflow-not-model.md) | Build the follow-up workflow, not a new AI model | Accepted |
| [0003](0003-alembic-migrations.md) | Alembic migrations, run on every deploy | Accepted |
| [0004](0004-reader-outside-vpc.md) | Reader Lambda outside the VPC, API Lambda inside with no internet | Accepted |
| [0005](0005-stigma-safe-messages.md) | Patient messages never reveal health information | Accepted |
| [0006](0006-tb-reader-model-design.md) | Design of a TB reader trained on partner data | Accepted for research |
