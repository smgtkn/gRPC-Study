from concurrent import futures
import grpc
import helloworld_pb2 as pb2
import helloworld_pb2_grpc as pb2_grpc

class Greeter(pb2_grpc.GreeterServicer):
    def SayHello(self, request, context):
        return pb2.HelloReply(message=f"Hello, {request.name}")

def main():
    with open("/certs/server.crt", "rb") as f: cert = f.read()
    with open("/certs/server.key", "rb") as f: key = f.read()
    creds = grpc.ssl_server_credentials(((key, cert),))

    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    pb2_grpc.add_GreeterServicer_to_server(Greeter(), server)
    server.add_secure_port("[::]:50051", creds)
    print("Server (TLS) listening on :50051 as 'server'")
    server.start()
    server.wait_for_termination()

if __name__ == "__main__":
    main()
