import os
from concurrent import futures

import grpc
from app import create_app
from app.grpc_servicer import AuthServiceServicer
from app.interceptors import RBACServerInterceptor

from shared import auth_pb2_grpc


def serve() -> None:
    app = create_app()
    grpc_port = os.getenv("GRPC_PORT", "50051")

    # Expense Service must pass the caller's JWT in gRPC metadata.
    method_roles_map: dict[str, list[str]] = {
        "/auth.AuthService/ValidateToken": ["user", "auditor", "admin"],
    }

    server = grpc.server(
        futures.ThreadPoolExecutor(max_workers=10),
        interceptors=(RBACServerInterceptor(app, method_roles_map),),
    )
    auth_pb2_grpc.add_AuthServiceServicer_to_server(
        AuthServiceServicer(app),
        server,
    )
    server.add_insecure_port(f"[::]:{grpc_port}")
    server.start()
    print(f"User Service gRPC listening on :{grpc_port}")
    server.wait_for_termination()


if __name__ == "__main__":
    serve()
