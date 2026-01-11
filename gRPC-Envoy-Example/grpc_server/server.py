# grpc_server/server.py
import grpc
from concurrent import futures
import time
from grpc_reflection.v1alpha import reflection

# Import the generated classes
import hello_pb2
import hello_pb2_grpc

# Create a class to define the server functions, derived from
# hello_pb2_grpc.GreeterServicer
class Greeter(hello_pb2_grpc.GreeterServicer):
    # The SayHello function takes a HelloRequest and returns a HelloReply
    def SayHello(self, request, context):
        response = hello_pb2.HelloReply()
        response.message = f"Hello, {request.name}!"
        print(f"Received request for '{request.name}', sending greeting.")
        return response

def serve():
    # Create a gRPC server
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))

    # Add the defined class to the server
    hello_pb2_grpc.add_GreeterServicer_to_server(Greeter(), server)
    
    
     #REFLECTION
    SERVICE_NAMES = (
        hello_pb2.DESCRIPTOR.services_by_name['Greeter'].full_name,
        reflection.SERVICE_NAME,
    )
    reflection.enable_server_reflection(SERVICE_NAMES, server)
    

    # Listen on port 50051
    print("Starting server. Listening on port 50051.")
    server.add_insecure_port('[::]:50051')
    # server.add_insecure_port('localhost:50051')  # Use 'localhost' for secure config example
    server.start()

    # Wait for the server to be terminated
    try:
        while True:
            time.sleep(86400)
    except KeyboardInterrupt:
        server.stop(0)

if __name__ == '__main__':
    serve()