import grpc
from concurrent import futures
import logging
import helloworld_pb2 as pb2
import helloworld_pb2_grpc as pb2_grpc


logging.basicConfig(level=logging.INFO)


class GreeterServicer(pb2_grpc.GreeterServicer):
    def SayHello(self, request, context):
        # request: HelloRequest with field `name`
        return greeter_pb2.HelloReply(message=f"Hello, {request.name}")


def serve(bind_addr="[::]:50051", max_workers=10):
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=max_workers))
    pb2_grpc.add_GreeterServicer_to_server(GreeterServicer(), server)

    server.add_insecure_port(bind_addr)
    server.start()
    logging.info("gRPC server started on %s (no reflection)", bind_addr)
    try:
        server.wait_for_termination()
    except KeyboardInterrupt:
        logging.info("Shutting down gRPC server")
        server.stop(0)


if __name__ == "__main__":
    serve()