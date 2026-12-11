"""Least-privilege role that lets GitHub Actions deploy Followthrough.

GitHub signs a short-lived OIDC token for each workflow run; AWS exchanges it
for one-hour credentials for this role. No long-lived AWS keys are stored in
GitHub. The trust policy accepts only runs of the given repository that use
the ``production`` environment, which is restricted to the ``main`` branch
(and can require a reviewer's approval for each deploy).

Deployed separately and only on request:

    cd infra
    npx aws-cdk@2.1150.0 deploy FollowthroughDeployAccess -c github_repo=OWNER/REPO \
        -c github_owner_id=OWNER_ID -c github_repo_id=REPO_ID

GitHub's OIDC subject names the repository with its numeric IDs
(``repo:OWNER@OWNER_ID/REPO@REPO_ID:environment:production``), which survive
renames. Get them from ``https://api.github.com/repos/OWNER/REPO`` (``owner.id``
and ``id``). Without the IDs only the older subject format
(``repo:OWNER/REPO:environment:production``) is trusted.

If the account already has the GitHub OIDC provider, pass its ARN with
``-c github_oidc_provider_arn=...`` so a second one is not created.
"""

from __future__ import annotations

from aws_cdk import CfnOutput, Duration, Stack
from aws_cdk import aws_iam as iam
from constructs import Construct

GITHUB_OIDC_HOST = "token.actions.githubusercontent.com"
CDK_QUALIFIER = "hnb659fds"  # the CDK default bootstrap qualifier


def oidc_subjects(github_repo: str, owner_id: str | None, repo_id: str | None) -> list[str]:
    """Exact OIDC subjects trusted: the production environment of one repository.

    GitHub now includes immutable owner and repository IDs in the subject;
    the older name-only format is kept so either form is accepted.
    """
    subjects = [f"repo:{github_repo}:environment:production"]
    if owner_id and repo_id:
        owner, repo = github_repo.split("/", 1)
        subjects.insert(0, f"repo:{owner}@{owner_id}/{repo}@{repo_id}:environment:production")
    return subjects


class DeployAccessStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        github_repo: str,
        app_stack_name: str,
        provider_arn: str | None = None,
        github_owner_id: str | None = None,
        github_repo_id: str | None = None,
        **kwargs: object,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)  # type: ignore[arg-type]
        if provider_arn:
            provider = iam.OpenIdConnectProvider.from_open_id_connect_provider_arn(self, "GitHub", provider_arn)
        else:
            provider = iam.OpenIdConnectProvider(
                self, "GitHub", url=f"https://{GITHUB_OIDC_HOST}", client_ids=["sts.amazonaws.com"]
            )

        role = iam.Role(
            self,
            "DeployRole",
            description=f"GitHub Actions deploys of {github_repo} (production environment only)",
            max_session_duration=Duration.hours(1),
            assumed_by=iam.WebIdentityPrincipal(
                provider.open_id_connect_provider_arn,
                conditions={
                    "StringEquals": {
                        f"{GITHUB_OIDC_HOST}:aud": "sts.amazonaws.com",
                        f"{GITHUB_OIDC_HOST}:sub": oidc_subjects(github_repo, github_owner_id, github_repo_id),
                    }
                },
            ),
        )

        account, region = self.account, self.region
        # CloudFormation changes go through the CDK bootstrap roles, which hold
        # the actual deployment permissions; this role can only assume them.
        role.add_to_policy(
            iam.PolicyStatement(
                actions=["sts:AssumeRole", "sts:TagSession"],
                resources=[f"arn:aws:iam::{account}:role/cdk-{CDK_QUALIFIER}-*-{account}-{region}"],
            )
        )
        stack_arn = f"arn:aws:cloudformation:{region}:{account}:stack/{app_stack_name}/*"
        role.add_to_policy(
            iam.PolicyStatement(
                actions=["cloudformation:DescribeStacks"],
                resources=[stack_arn, f"arn:aws:cloudformation:{region}:{account}:stack/CDKToolkit/*"],
            )
        )
        # tools/deploy.py after the stack update: create the database role
        # (RDS Data API with the admin secret), then run migrations.
        role.add_to_policy(
            iam.PolicyStatement(
                actions=["rds-data:ExecuteStatement"],
                resources=[f"arn:aws:rds:{region}:{account}:cluster:{app_stack_name.lower()}-database*"],
            )
        )
        role.add_to_policy(
            iam.PolicyStatement(
                actions=["secretsmanager:GetSecretValue"],
                resources=[f"arn:aws:secretsmanager:{region}:{account}:secret:{app_stack_name}DatabaseSecret-*"],
            )
        )
        role.add_to_policy(
            iam.PolicyStatement(
                actions=["lambda:InvokeFunction"],
                resources=[f"arn:aws:lambda:{region}:{account}:function:{app_stack_name}-ApiFunction*"],
            )
        )

        CfnOutput(self, "DeployRoleArn", value=role.role_arn)
