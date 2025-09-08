import grpc
import helloworld_pb2 as pb2
import helloworld_pb2_grpc as pb2_grpc

def main():
    # Trust the server cert for this demo (acts like a CA bundle here)
    with open("server.crt", "rb") as f:
        root_certs = f.read()

    # Create channel credentials
    creds = grpc.ssl_channel_credentials(root_certificates=root_certs)

    # The target must match the cert’s hostname/SAN (localhost)
    with grpc.secure_channel("localhost:50051", creds) as channel:
        stub = pb2_grpc.GreeterStub(channel)
        resp = stub.SayHello(pb2.HelloRequest(name="Smg"))
        print("✅ Server replied:", resp.message)

if __name__ == "__main__":
    main()
