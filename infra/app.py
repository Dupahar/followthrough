#!/usr/bin/env python3
"""CDK app for Followthrough. Deploy with tools/deploy.py, not directly."""

import os
from pathlib import Path

import aws_cdk as cdk
from deploy_access import DeployAccessStack
from stack import FollowthroughStack

ROOT = Path(__file__).resolve().parents[1]

app = cdk.App()
env = cdk.Environment(
    account=os.environ.get("CDK_DEFAULT_ACCOUNT"),
    region=os.environ.get("CDK_DEFAULT_REGION", "ap-south-1"),
)
FollowthroughStack(
    app,
    "Followthrough",
    build_dir=ROOT / "build" / "lambda",
    frontend_dir=ROOT / "frontend",
    env=env,
    description="Followthrough: follow-up of AI-flagged chest X-ray screening (prototype)",
)
# Optional: the role GitHub Actions uses to deploy (see infra/deploy_access.py).
github_repo = app.node.try_get_context("github_repo")
if github_repo:
    DeployAccessStack(
        app,
        "FollowthroughDeployAccess",
        github_repo=github_repo,
        app_stack_name="Followthrough",
        provider_arn=app.node.try_get_context("github_oidc_provider_arn"),
        github_owner_id=app.node.try_get_context("github_owner_id"),
        github_repo_id=app.node.try_get_context("github_repo_id"),
        env=env,
        description="Followthrough: GitHub Actions deploy role (OIDC, production environment only)",
    )
cdk.Tags.of(app).add("project", "followthrough")
app.synth()
