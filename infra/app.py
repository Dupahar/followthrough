#!/usr/bin/env python3
"""CDK app for Followthrough. Deploy with tools/deploy.py, not directly."""

import os
from pathlib import Path

import aws_cdk as cdk

from stack import FollowthroughStack

ROOT = Path(__file__).resolve().parents[1]

app = cdk.App()
FollowthroughStack(
    app,
    "Followthrough",
    build_dir=ROOT / "build" / "lambda",
    frontend_dir=ROOT / "frontend",
    env=cdk.Environment(
        account=os.environ.get("CDK_DEFAULT_ACCOUNT"),
        region=os.environ.get("CDK_DEFAULT_REGION", "ap-south-1"),
    ),
    description="Followthrough: follow-up of AI-flagged chest X-ray screening (prototype)",
)
cdk.Tags.of(app).add("project", "followthrough")
app.synth()
