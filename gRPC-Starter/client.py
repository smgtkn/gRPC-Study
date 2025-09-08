import grpc
import helloworld_pb2 as pb2
import helloworld_pb2_grpc as pb2_grpc

def main():
    # Insecure channel for local dev (matches server above)
    with grpc.insecure_channel("localhost:50051") as channel:
        stub = pb2_grpc.GreeterStub(channel)
        resp = stub.SayHello(pb2.HelloRequest(name="Smg"))
        print("Server replied:", resp.message)

if __name__ == "__main__":
    main()