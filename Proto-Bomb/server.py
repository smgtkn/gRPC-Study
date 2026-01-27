import grpc
from concurrent import futures
import os, psutil
from grpc_reflection.v1alpha import reflection
import service_pb2
import service_pb2_grpc

class BombService(service_pb2_grpc.BombServiceServicer):
    def SendLogs(self, request, context):
        process = psutil.Process(os.getpid())
        # The gRPC framework has already expanded the bomb in RAM before this line!
        mem_mb = process.memory_info().rss / (1024 * 1024)
        print(f"[SERVER] Received {len(request.entries)} entries. RAM Usage: {mem_mb:.2f} MB")
        return service_pb2.google_dot_protobuf_dot_empty__pb2.Empty()

def serve():
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=2))
    service_pb2_grpc.add_BombServiceServicer_to_server(BombService(), server)
    
    # Enable Reflection (The Reconnaissance Vector)
    SERVICE_NAMES = (
        service_pb2.DESCRIPTOR.services_by_name['BombService'].full_name,
        reflection.SERVICE_NAME,
    )
    reflection.enable_server_reflection(SERVICE_NAMES, server)
    
    server.add_insecure_port('[::]:50051')
    print("[*] Server started with Reflection on port 50051...")
    server.start()
    server.wait_for_termination()

if __name__ == '__main__':
    serve()