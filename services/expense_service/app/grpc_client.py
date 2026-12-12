import os

import grpc

from shared import auth_pb2, auth_pb2_grpc


class AuthGrpcClient:
    def __init__(self, target: str | None = None):
        self.target = target or os.getenv("USER_GRPC_URL", "user-service:50051")

    def validate_token(self, token: str) -> dict | None:
        raw = token.removeprefix("Bearer ").strip()
        with grpc.insecure_channel(self.target) as channel:
            stub = auth_pb2_grpc.AuthServiceStub(channel)
            metadata = (("authorization", f"Bearer {raw}"),)
            try:
                response = stub.ValidateToken(
                    auth_pb2.ValidateTokenRequest(token=raw),
                    metadata=metadata,
                    timeout=5,
                )
            except grpc.RpcError:
                return None

        if not response.is_valid:
            return None
        return {
            "user_id": int(response.user_id),
            "roles": list(response.roles),
        }


auth_client = AuthGrpcClient()
