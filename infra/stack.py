"""Followthrough on AWS (Mumbai, ap-south-1). Serverless, scales to near zero.

Browser ── CloudFront ──┬── /*      S3 (static frontend, private, OAC)
                        └── /api/*  API Gateway (HTTP API, Cognito JWT authorizer)
                                      └── API Lambda (in VPC, no internet route)
                                            └── Aurora Serverless v2 PostgreSQL (IAM auth, auto-pause)
Browser ── signed POST ──> S3 images bucket ── uploads/ event ──> Reader Lambda (ONNX model)
                                                                    └── invokes API Lambda with the result
EventBridge (every 3 h) ──> API Lambda: escalate overdue cases

Cost notes: no NAT gateway and no interface endpoints (the API Lambda needs
neither: it only talks to the database, and signs S3 URLs locally). Aurora
pauses after 5 idle minutes, so an idle system costs little beyond storage.
"""

from __future__ import annotations

from pathlib import Path

from aws_cdk import CfnOutput, Duration, RemovalPolicy, Stack
from aws_cdk import aws_apigatewayv2 as apigw
from aws_cdk import aws_apigatewayv2_authorizers as authorizers
from aws_cdk import aws_apigatewayv2_integrations as integrations
from aws_cdk import aws_cloudfront as cloudfront
from aws_cdk import aws_cloudfront_origins as origins
from aws_cdk import aws_cognito as cognito
from aws_cdk import aws_ec2 as ec2
from aws_cdk import aws_events as events
from aws_cdk import aws_events_targets as targets
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from aws_cdk import aws_rds as rds
from aws_cdk import aws_s3 as s3
from aws_cdk import aws_s3_deployment as s3deploy
from aws_cdk import aws_s3_notifications as s3n
from constructs import Construct

DB_NAME = "followthrough"
DB_APP_USER = "ft_app"


class FollowthroughStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, *, build_dir: Path, frontend_dir: Path, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)
        suffix = self.node.addr[-8:]

        # ---------------- network: private only ----------------
        vpc = ec2.Vpc(
            self,
            "Vpc",
            max_azs=2,
            nat_gateways=0,
            subnet_configuration=[
                ec2.SubnetConfiguration(name="private", subnet_type=ec2.SubnetType.PRIVATE_ISOLATED, cidr_mask=24)
            ],
        )
        private = ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_ISOLATED)
        api_sg = ec2.SecurityGroup(self, "ApiSg", vpc=vpc, description="API Lambda", allow_all_outbound=False)
        db_sg = ec2.SecurityGroup(self, "DbSg", vpc=vpc, description="Aurora", allow_all_outbound=False)
        db_sg.add_ingress_rule(api_sg, ec2.Port.tcp(5432), "API Lambda to Aurora")
        api_sg.add_egress_rule(db_sg, ec2.Port.tcp(5432), "API Lambda to Aurora")

        # ---------------- database ----------------
        cluster = rds.DatabaseCluster(
            self,
            "Database",
            engine=rds.DatabaseClusterEngine.aurora_postgres(version=rds.AuroraPostgresEngineVersion.of("16.10", "16")),
            writer=rds.ClusterInstance.serverless_v2("writer"),
            serverless_v2_min_capacity=0,
            serverless_v2_max_capacity=4,
            serverless_v2_auto_pause_duration=Duration.minutes(5),
            vpc=vpc,
            vpc_subnets=private,
            security_groups=[db_sg],
            default_database_name=DB_NAME,
            credentials=rds.Credentials.from_generated_secret("ftadmin"),
            iam_authentication=True,
            enable_data_api=True,  # used only by the deploy script to create the app's database role
            storage_encrypted=True,
            backup=rds.BackupProps(retention=Duration.days(7)),
            removal_policy=RemovalPolicy.SNAPSHOT,
        )

        # ---------------- storage ----------------
        # A fixed name lets the web security policy refer to the bucket's host
        # without a dependency loop (the bucket's upload rule refers to the site).
        images_bucket_name = f"followthrough-images-{self.account}-{suffix}"
        images = s3.Bucket(
            self,
            "Images",
            bucket_name=images_bucket_name,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            enforce_ssl=True,
            object_ownership=s3.ObjectOwnership.BUCKET_OWNER_ENFORCED,
            removal_policy=RemovalPolicy.RETAIN,
        )
        site = s3.Bucket(
            self,
            "Site",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            enforce_ssl=True,
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
        )

        # ---------------- API Lambda ----------------
        api_fn = lambda_.Function(
            self,
            "ApiFunction",
            runtime=lambda_.Runtime.PYTHON_3_13,
            architecture=lambda_.Architecture.ARM_64,
            handler="followthrough.aws.api_handler.handler",
            code=lambda_.Code.from_asset(str(build_dir / "api")),
            memory_size=1024,
            timeout=Duration.seconds(29),
            vpc=vpc,
            vpc_subnets=private,
            security_groups=[api_sg],
            environment={
                "FOLLOWTHROUGH_AUTH": "jwt",
                "FOLLOWTHROUGH_DB_HOST": cluster.cluster_endpoint.hostname,
                "FOLLOWTHROUGH_DB_NAME": DB_NAME,
                "FOLLOWTHROUGH_DB_USER": DB_APP_USER,
                "FOLLOWTHROUGH_STORAGE": f"s3:{images.bucket_name}",
                "FOLLOWTHROUGH_FRONTEND_DIR": "",
            },
            log_group=logs.LogGroup(
                self, "ApiLogs", retention=logs.RetentionDays.ONE_MONTH, removal_policy=RemovalPolicy.DESTROY
            ),
        )
        cluster.grant_connect(api_fn, DB_APP_USER)
        images.grant_read_write(api_fn)  # signs upload forms and view links

        # ---------------- reader Lambda ----------------
        reader_fn = lambda_.Function(
            self,
            "ReaderFunction",
            runtime=lambda_.Runtime.PYTHON_3_13,
            architecture=lambda_.Architecture.ARM_64,
            handler="followthrough.aws.reader_handler.handler",
            code=lambda_.Code.from_asset(str(build_dir / "reader")),
            memory_size=2048,
            timeout=Duration.seconds(90),
            retry_attempts=1,
            environment={
                "FOLLOWTHROUGH_BUCKET": images.bucket_name,
                "FOLLOWTHROUGH_API_FUNCTION": api_fn.function_name,
                "FOLLOWTHROUGH_MODEL_DIR": "/var/task/model",
            },
            log_group=logs.LogGroup(
                self, "ReaderLogs", retention=logs.RetentionDays.ONE_MONTH, removal_policy=RemovalPolicy.DESTROY
            ),
        )
        images.grant_read(reader_fn, "uploads/*")
        images.grant_put(reader_fn, "heatmaps/*")
        api_fn.grant_invoke(reader_fn)
        images.add_event_notification(
            s3.EventType.OBJECT_CREATED, s3n.LambdaDestination(reader_fn), s3.NotificationKeyFilter(prefix="uploads/")
        )

        # ---------------- deadline job ----------------
        events.Rule(
            self,
            "EscalateSchedule",
            schedule=events.Schedule.rate(Duration.hours(3)),
            targets=[
                targets.LambdaFunction(
                    api_fn, event=events.RuleTargetInput.from_object({"followthrough_internal": "escalate"})
                )
            ],
        )

        # ---------------- HTTP API ----------------
        http_api = apigw.HttpApi(self, "HttpApi", description="Followthrough API")
        stage = http_api.default_stage.node.default_child
        stage.add_property_override("DefaultRouteSettings.ThrottlingBurstLimit", 50)
        stage.add_property_override("DefaultRouteSettings.ThrottlingRateLimit", 20)

        # ---------------- web front end ----------------
        api_origin = origins.HttpOrigin(f"{http_api.api_id}.execute-api.{self.region}.amazonaws.com")
        cognito_domain_prefix = f"followthrough-{suffix}"
        cognito_host = f"{cognito_domain_prefix}.auth.{self.region}.amazoncognito.com"
        images_host = f"{images_bucket_name}.s3.{self.region}.amazonaws.com"
        csp = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            f"img-src 'self' data: https://{images_host}; "
            f"connect-src 'self' https://{cognito_host} https://{images_host}; "
            f"form-action 'self' https://{cognito_host}; frame-ancestors 'none'; base-uri 'none'; object-src 'none'"
        )
        headers = cloudfront.ResponseHeadersPolicy(
            self,
            "SecurityHeaders",
            security_headers_behavior=cloudfront.ResponseSecurityHeadersBehavior(
                content_security_policy=cloudfront.ResponseHeadersContentSecurityPolicy(
                    content_security_policy=csp, override=True
                ),
                strict_transport_security=cloudfront.ResponseHeadersStrictTransportSecurity(
                    access_control_max_age=Duration.days(365), include_subdomains=True, override=True
                ),
                content_type_options=cloudfront.ResponseHeadersContentTypeOptions(override=True),
                frame_options=cloudfront.ResponseHeadersFrameOptions(
                    frame_option=cloudfront.HeadersFrameOption.DENY, override=True
                ),
                referrer_policy=cloudfront.ResponseHeadersReferrerPolicy(
                    referrer_policy=cloudfront.HeadersReferrerPolicy.NO_REFERRER, override=True
                ),
            ),
        )
        distribution = cloudfront.Distribution(
            self,
            "Web",
            default_root_object="index.html",
            price_class=cloudfront.PriceClass.PRICE_CLASS_200,  # includes edge locations in India
            default_behavior=cloudfront.BehaviorOptions(
                origin=origins.S3BucketOrigin.with_origin_access_control(site),
                viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                cache_policy=cloudfront.CachePolicy.CACHING_OPTIMIZED,
                response_headers_policy=headers,
            ),
            additional_behaviors={
                "/api/*": cloudfront.BehaviorOptions(
                    origin=api_origin,
                    viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.HTTPS_ONLY,
                    allowed_methods=cloudfront.AllowedMethods.ALLOW_ALL,
                    cache_policy=cloudfront.CachePolicy.CACHING_DISABLED,
                    origin_request_policy=cloudfront.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
                    response_headers_policy=headers,
                )
            },
        )
        site_url = f"https://{distribution.distribution_domain_name}/"

        images.add_cors_rule(
            allowed_methods=[s3.HttpMethods.POST],
            allowed_origins=[f"https://{distribution.distribution_domain_name}"],
            allowed_headers=["*"],
            max_age=3000,
        )

        # ---------------- sign-in ----------------
        users = cognito.UserPool(
            self,
            "Users",
            self_sign_up_enabled=False,  # staff accounts are created by an administrator
            sign_in_aliases=cognito.SignInAliases(username=True),
            sign_in_case_sensitive=False,
            feature_plan=cognito.FeaturePlan.LITE,
            password_policy=cognito.PasswordPolicy(
                min_length=12,
                require_digits=True,
                require_lowercase=True,
                require_uppercase=True,
                require_symbols=False,
            ),
            account_recovery=cognito.AccountRecovery.NONE,
            removal_policy=RemovalPolicy.DESTROY,
        )
        users.add_domain("Domain", cognito_domain=cognito.CognitoDomainOptions(domain_prefix=cognito_domain_prefix))
        client = users.add_client(
            "Web",
            generate_secret=False,
            prevent_user_existence_errors=True,
            supported_identity_providers=[cognito.UserPoolClientIdentityProvider.COGNITO],
            access_token_validity=Duration.hours(1),
            id_token_validity=Duration.hours(1),
            refresh_token_validity=Duration.hours(12),
            o_auth=cognito.OAuthSettings(
                flows=cognito.OAuthFlows(authorization_code_grant=True),
                scopes=[cognito.OAuthScope.OPENID, cognito.OAuthScope.PROFILE],
                callback_urls=[site_url, "http://localhost:8000/"],
                logout_urls=[site_url, "http://localhost:8000/"],
            ),
        )

        integration = integrations.HttpLambdaIntegration("ApiIntegration", api_fn)
        http_api.add_routes(
            path="/api/{proxy+}",
            methods=[apigw.HttpMethod.ANY],
            integration=integration,
            authorizer=authorizers.HttpUserPoolAuthorizer("Cognito", users, user_pool_clients=[client]),
        )
        http_api.add_routes(path="/api/health", methods=[apigw.HttpMethod.GET], integration=integration)

        s3deploy.BucketDeployment(
            self,
            "DeploySite",
            sources=[
                s3deploy.Source.asset(str(frontend_dir), exclude=["config.json"]),
                s3deploy.Source.json_data(
                    "config.json",
                    {"auth": "cognito", "cognitoDomain": cognito_host, "clientId": client.user_pool_client_id},
                ),
            ],
            destination_bucket=site,
            distribution=distribution,
            distribution_paths=["/*"],
            memory_limit=256,
        )

        # ---------------- outputs (read by tools/deploy.py) ----------------
        CfnOutput(self, "SiteUrl", value=site_url)
        CfnOutput(self, "UserPoolId", value=users.user_pool_id)
        CfnOutput(self, "ApiFunctionName", value=api_fn.function_name)
        CfnOutput(self, "ClusterArn", value=cluster.cluster_arn)
        CfnOutput(self, "DbSecretArn", value=cluster.secret.secret_arn)
        CfnOutput(self, "ImagesBucket", value=images.bucket_name)
