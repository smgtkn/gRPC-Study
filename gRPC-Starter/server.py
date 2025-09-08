from concurrent import futures
import grpc
import helloworld_pb2 as pb2
import helloworld_pb2_grpc as pb2_grpc

class Greeter(pb2_grpc.GreeterServicer):
    def SayHello(self, request, context):
        # request is HelloRequest(name=...)
        msg = f"Hello, {request.name}"
        return pb2.HelloReply(message=msg)

def serve():
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    pb2_grpc.add_GreeterServicer_to_server(Greeter(), server)

    # Insecure (simple for local dev). We’ll add TLS below.
    server.add_insecure_port("[::]:50051")
    print("gRPC server listening on 0.0.0.0:50051")
    server.start()
    server.wait_for_termination()

if __name__ == "__main__":
    serve()
