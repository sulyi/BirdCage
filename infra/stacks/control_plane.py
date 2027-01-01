"""Control-plane AWS CDK stack."""

from aws_cdk import CfnOutput, Duration, Stack
from aws_cdk import aws_apigatewayv2 as apigwv2
from aws_cdk import aws_dynamodb as dynamodb
from aws_cdk import aws_events as events
from aws_cdk import aws_events_targets as targets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_secretsmanager as secrets
from aws_cdk.aws_apigatewayv2_integrations import HttpLambdaIntegration
from constructs import Construct


class ControlPlaneStack(Stack):
    """Creates the serverless control-plane resources."""

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        clients = dynamodb.Table(
            self,
            "ClientTable",
            partition_key=dynamodb.Attribute(
                name="client_id",
                type=dynamodb.AttributeType.STRING,
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            point_in_time_recovery_specification=dynamodb.PointInTimeRecoverySpecification(
                point_in_time_recovery_enabled=True
            ),
        )
        infrastructure = dynamodb.Table(
            self,
            "InfrastructureTable",
            partition_key=dynamodb.Attribute(
                name="id",
                type=dynamodb.AttributeType.STRING,
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
        )
        conversations = dynamodb.Table(
            self,
            "ConversationTable",
            partition_key=dynamodb.Attribute(
                name="conversation_id",
                type=dynamodb.AttributeType.STRING,
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            time_to_live_attribute="expires_at",
        )

        signing_secret_name = self.node.try_get_context("signingKeySecretName")
        signing_key_secret = (
            secrets.Secret.from_secret_name_v2(
                self,
                "SigningKeySecret",
                signing_secret_name or "birdcage/jwt-signing-key",
            )
        )
        issuer = self.node.try_get_context("jwtIssuer") or "auth.example.com"
        audience = self.node.try_get_context("jwtAudience") or "inference-api"
        jwks_uri = self.node.try_get_context("jwtJwksUri") or ""

        common_environment = {
            "CLIENT_TABLE_NAME": clients.table_name,
            "INFRASTRUCTURE_TABLE_NAME": infrastructure.table_name,
            "CONVERSATION_TABLE_NAME": conversations.table_name,
            "SIGNING_KEY_SECRET_NAME": signing_key_secret.secret_name,
            "JWT_ISSUER": issuer,
            "JWT_AUDIENCE": audience,
        }
        code = lambda_.Code.from_asset("src")

        auth = lambda_.Function(
            self,
            "AuthLambda",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="birdcage.control_plane.auth_lambda.handler",
            code=code,
            timeout=Duration.seconds(10),
            memory_size=256,
            environment=common_environment,
        )
        health = lambda_.Function(
            self,
            "HealthLambda",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="birdcage.control_plane.health_lambda.handler",
            code=code,
            timeout=Duration.seconds(10),
            memory_size=128,
            environment=common_environment,
        )
        lifecycle = lambda_.Function(
            self,
            "LifecycleLambda",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="birdcage.control_plane.lifecycle_lambda.handler",
            code=code,
            timeout=Duration.seconds(30),
            memory_size=256,
            environment={
                **common_environment,
                "ECS_CLUSTER_NAME": self.node.try_get_context("ecsClusterName") or "",
                "ECS_SERVICE_NAME": self.node.try_get_context("ecsServiceName") or "",
                "EC2_LAUNCH_TEMPLATE_ID": self.node.try_get_context("ec2LaunchTemplateId")
                or "",
            },
        )

        clients.grant_read_data(auth)
        infrastructure.grant_read_write_data(health)
        infrastructure.grant_read_write_data(lifecycle)
        signing_key_secret.grant_read(auth)
        conversations.grant_read_write_data(lifecycle)
        lifecycle.add_to_role_policy(
            iam.PolicyStatement(
                actions=["ec2:RunInstances", "ec2:DescribeInstances", "ec2:TerminateInstances"],
                resources=["*"],
            )
        )
        lifecycle.add_to_role_policy(
            iam.PolicyStatement(
                actions=["ecs:UpdateService", "ecs:DescribeServices"],
                resources=["*"],
            )
        )

        api = apigwv2.HttpApi(
            self,
            "PublicApi",
            api_name="BirdCage",
            create_default_stage=True,
        )
        api.add_routes(
            path="/auth/token",
            methods=[apigwv2.HttpMethod.POST],
            integration=HttpLambdaIntegration("AuthIntegration", auth),
        )
        api.add_routes(
            path="/health",
            methods=[apigwv2.HttpMethod.GET],
            integration=HttpLambdaIntegration("HealthIntegration", health),
        )

        if jwks_uri:
            jwt_authorizer = apigwv2.HttpJwtAuthorizer(
                "JwtAuthorizer",
                identity_source=["$request.header.Authorization"],
                jwt_audience=[audience],
                jwt_issuer=issuer,
                jwks_uri=jwks_uri,
            )
            api.add_routes(
                path="/inference",
                methods=[apigwv2.HttpMethod.POST],
                integration=HttpLambdaIntegration("InferenceLifecycleIntegration", lifecycle),
                authorizer=jwt_authorizer,
            )
        else:
            api.add_routes(
                path="/inference",
                methods=[apigwv2.HttpMethod.POST],
                integration=HttpLambdaIntegration("InferenceLifecycleIntegration", lifecycle),
            )

        rule = events.Rule(
            self,
            "Ec2StateChangeRule",
            event_pattern=events.EventPattern(
                source=["aws.ec2"],
                detail_type=["EC2 Instance State-change Notification"],
            ),
        )
        rule.add_target(targets.LambdaFunction(lifecycle))

        CfnOutput(self, "ApiEndpoint", value=api.url or "")
        CfnOutput(self, "ClientTableName", value=clients.table_name)
        CfnOutput(self, "InfrastructureTableName", value=infrastructure.table_name)
        CfnOutput(self, "ConversationTableName", value=conversations.table_name)
