import grpc

from app.auth import validate_access_token


class RBACServerInterceptor(grpc.ServerInterceptor):
    """gRPC interceptor that enforces JWT + roles from metadata."""

    def __init__(self, flask_app, method_roles_map: dict[str, list[str]]):
        self.flask_app = flask_app
        self.method_roles_map = method_roles_map

    def intercept_service(self, continuation, handler_call_details):
        method = handler_call_details.method
        required_roles = self.method_roles_map.get(method, [])

        if not required_roles:
            return continuation(handler_call_details)

        metadata = dict(handler_call_details.invocation_metadata or [])
        token = metadata.get("authorization") or metadata.get("Authorization")

        if not token or not self._validate_and_check_roles(token, required_roles):
            def abort_handler(request, context):
                context.abort(
                    grpc.StatusCode.PERMISSION_DENIED,
                    "Access denied by gRPC RBAC Interceptor",
                )

            return grpc.unary_unary_rpc_method_handler(abort_handler)

        return continuation(handler_call_details)

    def _validate_and_check_roles(self, token: str, required_roles: list[str]) -> bool:
        with self.flask_app.app_context():
            payload = validate_access_token(token)
            if payload is None:
                return False
            user_roles = payload.get("roles", [])
            return any(role in user_roles for role in required_roles)
