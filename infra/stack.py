"""Followthrough on AWS (Mumbai, ap-south-1). Serverless, scales to near zero.

Browser ── CloudFront ──┬── /*      S3 (static frontend, private, OAC)
                        └── /api/*  API Gateway (HTTP API, Cognito JWT authorizer)
                                      └── API Lambda (in VPC, no internet route)
                                            └── Aurora Serverless v2 PostgreSQL (IAM auth, auto-pause)
Browser ── signed POST ──> S3 images bucket ── uploads/ event ──> Reader Lambda (ONNX model)
                                                                    └── invokes API Lambda with the result
EventBridge (every 3 h) ──> API Lambda: escalate overdue cases
Failed reads ──> SQS dead-letter queue. Alarms ──> SNS topic (optional email).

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
from aws_cdk import aws_cloudwatch as cloudwatch
from aws_cdk import aws_cloudwatch_actions as cw_actions
from aws_cdk import aws_cognito as cognito
from aws_cdk import aws_ec2 as ec2
from aws_cdk import aws_events as events
from aws_cdk import aws_events_targets as targets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_lambda_destinations as destinations
from aws_cdk import aws_logs as logs
from aws_cdk import aws_rds as rds
from aws_cdk import aws_s3 as s3
from aws_cdk import aws_s3_deployment as s3deploy
from aws_cdk import aws_s3_notifications as s3n
from aws_cdk import aws_sns as sns
from aws_cdk import aws_sns_subscriptions as subscriptions
from aws_cdk import aws_sqs as sqs
from constructs import Construct

DB_NAME = "followthrough"
DB_APP_USER = "ft_app"
# Access log line for every API request. No request bodies, so no patient data.
ACCESS_LOG_FORMAT = (
    '{"requestId":"$context.requestId","time":"$context.requestTime","ip":"$context.identity.sourceIp",'
    '"method":"$context.httpMethod","path":"$context.path","status":"$context.status",'
    '"latencyMs":"$context.responseLatency","integrationLatencyMs":"$context.integrationLatency",'
    '"user":"$context.authorizer.claims.username","authError":"$context.authorizer.error",'
    '"integrationError":"$context.integrationErrorMessage"}'
)


class FollowthroughStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, *, build_dir: Path, frontend_dir: Path, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)
        suffix = self.node.addr[-8:]
        # Deploy once with -c allow_destroy=true before "cdk destroy" (see docs/deployment.md).
        allow_destroy = str(self.node.try_get_context("allow_destroy")).lower() == "true"
        alarm_email = self.node.try_get_context("alarm_email")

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
            backup=rds.BackupProps(retention=Duration.days(14), preferred_window="20:30-21:30"),  # 02:00 IST
            preferred_maintenance_window="sun:21:45-sun:22:45",
            deletion_protection=not allow_destroy,
            copy_tags_to_snapshot=True,
            cloudwatch_logs_exports=["postgresql"],
            cloudwatch_logs_retention=logs.RetentionDays.ONE_MONTH,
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
            # Overwritten or deleted images stay recoverable for 30 days.
            versioned=True,
            lifecycle_rules=[
                s3.LifecycleRule(
                    noncurrent_version_expiration=Duration.days(30),
                    abort_incomplete_multipart_upload_after=Duration.days(1),
                )
            ],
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

        # ---------------- observability shared by both functions ----------------
        observability = {
            "logging_format": lambda_.LoggingFormat.JSON,
            "application_log_level_v2": lambda_.ApplicationLogLevel.INFO,
            "system_log_level_v2": lambda_.SystemLogLevel.WARN,
            "tracing": lambda_.Tracing.ACTIVE,
        }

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
            # Each instance holds one database connection; 50 stays well under
            # Aurora's connection limit at 4 capacity units and far above the
            # API's throttle (20 requests/second at about 100 ms each).
            reserved_concurrent_executions=50,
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
            **observability,
        )
        cluster.grant_connect(api_fn, DB_APP_USER)
        images.grant_read_write(api_fn)  # signs upload forms and view links

        # ---------------- reader Lambda ----------------
        # S3 invokes the reader asynchronously; anything that still fails after
        # one retry lands here for inspection and replay (see docs/runbook.md).
        failed_reads = sqs.Queue(
            self,
            "FailedReads",
            retention_period=Duration.days(14),
            encryption=sqs.QueueEncryption.SQS_MANAGED,
            enforce_ssl=True,
        )
        reader_fn = lambda_.Function(
            self,
            "ReaderFunction",
            runtime=lambda_.Runtime.PYTHON_3_13,
            architecture=lambda_.Architecture.ARM_64,
            handler="followthrough.aws.reader_handler.handler",
            code=lambda_.Code.from_asset(str(build_dir / "reader")),
            memory_size=2048,
            timeout=Duration.seconds(90),
            # Bounds cost during upload bursts; extra reads wait and are retried by Lambda.
            reserved_concurrent_executions=10,
            retry_attempts=1,
            on_failure=destinations.SqsDestination(failed_reads),
            environment={
                "FOLLOWTHROUGH_BUCKET": images.bucket_name,
                "FOLLOWTHROUGH_API_FUNCTION": api_fn.function_name,
                "FOLLOWTHROUGH_MODEL_DIR": "/var/task/model",
            },
            log_group=logs.LogGroup(
                self, "ReaderLogs", retention=logs.RetentionDays.ONE_MONTH, removal_policy=RemovalPolicy.DESTROY
            ),
            **observability,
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
        access_logs = logs.LogGroup(
            self, "ApiAccessLogs", retention=logs.RetentionDays.ONE_MONTH, removal_policy=RemovalPolicy.DESTROY
        )
        stage.add_property_override("AccessLogSettings.DestinationArn", access_logs.log_group_arn)
        stage.add_property_override("AccessLogSettings.Format", ACCESS_LOG_FORMAT)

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
            # Authenticator-app codes; staff can opt in now, and a site can make it mandatory.
            mfa=cognito.Mfa.OPTIONAL,
            mfa_second_factor=cognito.MfaSecondFactor(sms=False, otp=True),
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
            # Browsers revalidate on every visit (a cheap 304 when unchanged), so
            # after a deploy nobody runs a new index.html with an old app.js.
            cache_control=[s3deploy.CacheControl.no_cache()],
            memory_limit=256,
        )

        # ---------------- ticket sync (optional) ----------------
        # Sends case changes (no personal data) to an outside ticketing system,
        # for example the Jira Service Management app in integrations/jira-forge.
        # It sits outside the VPC because the API function has no internet
        # access, and does nothing until its two Parameter Store settings exist.
        notify_params = "/followthrough/jira"
        notifier_fn = lambda_.Function(
            self,
            "NotifierFunction",
            runtime=lambda_.Runtime.PYTHON_3_13,
            architecture=lambda_.Architecture.ARM_64,
            handler="followthrough.aws.notifier_handler.handler",
            code=lambda_.Code.from_asset(str(build_dir / "api")),
            memory_size=256,
            timeout=Duration.seconds(120),
            # One sync at a time, so two runs never create the same ticket twice.
            reserved_concurrent_executions=1,
            retry_attempts=1,
            environment={
                "FOLLOWTHROUGH_API_FUNCTION": api_fn.function_name,
                "FOLLOWTHROUGH_SITE_URL": site_url,
                "FOLLOWTHROUGH_NOTIFY_PARAMS": notify_params,
            },
            log_group=logs.LogGroup(
                self, "NotifierLogs", retention=logs.RetentionDays.ONE_MONTH, removal_policy=RemovalPolicy.DESTROY
            ),
            **observability,
        )
        api_fn.grant_invoke(notifier_fn)
        notifier_fn.add_to_role_policy(
            iam.PolicyStatement(
                actions=["ssm:GetParameters"],
                resources=[f"arn:aws:ssm:{self.region}:{self.account}:parameter{notify_params}/*"],
            )
        )
        notifier_fn.grant_invoke(reader_fn)
        reader_fn.add_environment("FOLLOWTHROUGH_NOTIFIER_FUNCTION", notifier_fn.function_name)
        # Also after each deadline check (offset by a few minutes), when the database is awake anyway.
        events.Rule(
            self,
            "NotifySchedule",
            schedule=events.Schedule.rate(Duration.hours(3)),
            targets=[targets.LambdaFunction(notifier_fn)],
        )

        # ---------------- alarms and dashboard ----------------
        alarm_topic = sns.Topic(self, "Alarms", display_name="Followthrough alarms", enforce_ssl=True)
        if alarm_email:
            alarm_topic.add_subscription(subscriptions.EmailSubscription(alarm_email))
        five_min = Duration.minutes(5)
        alarm_specs = [
            ("ApiErrors", "API Lambda raised errors", api_fn.metric_errors(period=five_min), 1),
            (
                "ApiThrottles",
                "API Lambda was throttled (concurrency limit)",
                api_fn.metric_throttles(period=five_min),
                1,
            ),
            ("Api5xx", "API returned server errors", http_api.metric_server_error(period=five_min), 3),
            ("ReaderErrors", "X-ray reader raised errors", reader_fn.metric_errors(period=five_min), 1),
            (
                "FailedReads",
                "An X-ray read failed after retrying; see the dead-letter queue",
                failed_reads.metric_approximate_number_of_messages_visible(period=five_min, statistic="Maximum"),
                1,
            ),
        ]
        for alarm_id, description, metric, threshold in alarm_specs:
            alarm = cloudwatch.Alarm(
                self,
                f"{alarm_id}Alarm",
                alarm_description=description,
                metric=metric,
                threshold=threshold,
                evaluation_periods=1,
                comparison_operator=cloudwatch.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
                treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
            )
            alarm.add_alarm_action(cw_actions.SnsAction(alarm_topic))

        db_capacity = cloudwatch.Metric(
            namespace="AWS/RDS",
            metric_name="ServerlessDatabaseCapacity",
            dimensions_map={"DBClusterIdentifier": cluster.cluster_identifier},
            period=five_min,
            statistic="Maximum",
        )
        dashboard = cloudwatch.Dashboard(self, "Dashboard", dashboard_name=f"Followthrough-{suffix}")
        dashboard.add_widgets(
            cloudwatch.GraphWidget(
                title="API requests and errors",
                left=[http_api.metric_count(period=five_min)],
                right=[http_api.metric_client_error(period=five_min), http_api.metric_server_error(period=five_min)],
            ),
            cloudwatch.GraphWidget(
                title="API latency (p50 / p95)",
                left=[
                    http_api.metric_latency(period=five_min, statistic="p50"),
                    http_api.metric_latency(period=five_min, statistic="p95"),
                ],
            ),
            cloudwatch.GraphWidget(
                title="Lambda errors and throttles",
                left=[api_fn.metric_errors(period=five_min), reader_fn.metric_errors(period=five_min)],
                right=[api_fn.metric_throttles(period=five_min), reader_fn.metric_throttles(period=five_min)],
            ),
        )
        dashboard.add_widgets(
            cloudwatch.GraphWidget(
                title="X-ray reads (invocations / duration p95)",
                left=[reader_fn.metric_invocations(period=five_min)],
                right=[reader_fn.metric_duration(period=five_min, statistic="p95")],
            ),
            cloudwatch.GraphWidget(title="Database capacity (ACU; 0 = paused)", left=[db_capacity]),
            cloudwatch.SingleValueWidget(
                title="Failed reads waiting",
                metrics=[failed_reads.metric_approximate_number_of_messages_visible(period=five_min)],
            ),
        )

        # ---------------- outputs (read by tools/deploy.py) ----------------
        CfnOutput(self, "SiteUrl", value=site_url)
        CfnOutput(self, "UserPoolId", value=users.user_pool_id)
        CfnOutput(self, "ApiFunctionName", value=api_fn.function_name)
        CfnOutput(self, "ClusterArn", value=cluster.cluster_arn)
        CfnOutput(self, "DbSecretArn", value=cluster.secret.secret_arn)
        CfnOutput(self, "ImagesBucket", value=images.bucket_name)
        CfnOutput(self, "FailedReadsQueueUrl", value=failed_reads.queue_url)
        CfnOutput(self, "AlarmTopicArn", value=alarm_topic.topic_arn)
        CfnOutput(self, "DashboardName", value=dashboard.dashboard_name)
        CfnOutput(self, "NotifierFunctionName", value=notifier_fn.function_name)
