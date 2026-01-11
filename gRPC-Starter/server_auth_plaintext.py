import grpc
from concurrent import futures
import helloworld_pb2 as pb2
import helloworld_pb2_grpc as pb2_grpc
from grpc_reflection.v1alpha import reflection

# 1. Define the Authorization Interceptor
class AuthInterceptor(grpc.ServerInterceptor):
    def __init__(self, expected_token):
        self._expected_token = expected_token

    def intercept_service(self, continuation, handler_call_details):
        # Extract metadata (headers) from the call
        metadata = dict(handler_call_details.invocation_metadata)
        
        # Check for the 'authorization' key
        # Standard practice is 'Bearer <token>'
        auth_header = metadata.get('authorization')

        if auth_header != self._expected_token:
            # If the token is missing or wrong, abort the call
            return self._abort_with_status(
                grpc.StatusCode.UNAUTHENTICATED, 
                "Missing or invalid authorization token"
            )

        # Token is valid, continue to the service implementation
        return continuation(handler_call_details)

    def _abort_with_status(self, code, details):
        """Helper to terminate the RPC with an error status."""
        def abort(request, context):
            context.abort(code, details)
        return grpc.unary_unary_rpc_method_handler(abort)

# 2. Service Implementation
class Greeter(pb2_grpc.GreeterServicer):
    def SayHello(self, request, context):
        return pb2.HelloReply(message=f"Hello, {request.name}!")

def serve():
    # Define your secret token
    SECRET_TOKEN = "Bearer my-super-secret-key"

    # Load TLS credentials
    # with open("server.crt", "rb") as f:
    #     server_cert = f.read()
    # with open("server.key", "rb") as f:
    #     server_key = f.read()
    # server_creds = grpc.ssl_server_credentials(((server_key, server_cert),))

    # Initialize server with the Interceptor
    server = grpc.server(
        futures.ThreadPoolExecutor(max_workers=10),
        interceptors=(AuthInterceptor(SECRET_TOKEN),)
    )

    # Add the Greeter service
    pb2_grpc.add_GreeterServicer_to_server(Greeter(), server)

    # Enable Reflection (for tools like grpcurl)
    SERVICE_NAMES = (
        pb2.DESCRIPTOR.services_by_name['Greeter'].full_name,
        reflection.SERVICE_NAME,
    )
    reflection.enable_server_reflection(SERVICE_NAMES, server)

    # Start the server on a secure port
    server.add_insecure_port("[::]:50051")
    print(f"🔒 Plaintext gRPC server running on port 50051")
    print(f"🔑 Expected Header: 'authorization: {SECRET_TOKEN}'")
    
    server.start()
    server.wait_for_termination()

if __name__ == "__main__":
    serve()