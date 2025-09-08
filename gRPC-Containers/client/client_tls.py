import grpc
import helloworld_pb2 as pb2
import helloworld_pb2_grpc as pb2_grpc

def main():
    with open("/certs/ca.crt", "rb") as f:
        ca = f.read()
    # Hostname must match SAN=DNS:server in server cert
    creds = grpc.ssl_channel_credentials(root_certificates=ca)
    with grpc.secure_channel("server:50051", creds) as channel:
        stub = pb2_grpc.GreeterStub(channel)
        resp = stub.SayHello(pb2.HelloRequest(name="Smg"))
        print("Client received:", resp.message)

if __name__ == "__main__":
    main()
