from concurrent import futures
import grpc
import helloworld_pb2 as pb2
import helloworld_pb2_grpc as pb2_grpc
from grpc_reflection.v1alpha import reflection
class Greeter(pb2_grpc.GreeterServicer):
    def SayHello(self, request, context):
        return pb2.HelloReply(message=f"Hello, {request.name}")

def serve():
    # Load server cert and private key
    with open("server.crt", "rb") as f:
        server_cert = f.read()
    with open("server.key", "rb") as f:
        server_key = f.read()

    # Create TLS creds (server-auth only)
    server_creds = grpc.ssl_server_credentials(((server_key, server_cert),))

    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    pb2_grpc.add_GreeterServicer_to_server(Greeter(), server)


    SERVICE_NAMES = (
        pb2.DESCRIPTOR.services_by_name['Greeter'].full_name,
        reflection.SERVICE_NAME,
    )
    reflection.enable_server_reflection(SERVICE_NAMES, server)

    # Secure port
    server.add_secure_port("[::]:50051", server_creds)
    print("🔒 TLS gRPC server listening on 0.0.0.0:50051 (CN/SAN: localhost)")
    server.start()
    server.wait_for_termination()

if __name__ == "__main__":
    serve()
