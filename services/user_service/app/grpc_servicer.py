from app.auth import validate_access_token
from shared import auth_pb2, auth_pb2_grpc


class AuthServiceServicer(auth_pb2_grpc.AuthServiceServicer):
    def __init__(self, flask_app):
        self.flask_app = flask_app

    def ValidateToken(self, request, context):
        with self.flask_app.app_context():
            payload = validate_access_token(request.token)
            if payload is None:
                return auth_pb2.ValidateTokenResponse(
                    is_valid=False,
                    user_id="",
                    roles=[],
                )
            return auth_pb2.ValidateTokenResponse(
                is_valid=True,
                user_id=payload["user_id"],
                roles=payload["roles"],
            )
