import grpc
from concurrent import futures
import os, psutil
from grpc_reflection.v1alpha import reflection
import service_pb2
import service_pb2_grpc

# We remove the resource.setrlimit because macOS blocks it

class BombService(service_pb2_grpc.BombServiceServicer):
    def SendLogs(self, request, context):
        process = psutil.Process(os.getpid())
        mem_mb = process.memory_info().rss / (1024 * 1024)
        
        # --- SIMULATED OOM KILLER ---
        # If we exceed 1024 MB, we force-kill the process
        if mem_mb > 1024:
            print(f"\n[!!!] CRITICAL: RAM usage ({mem_mb:.2f} MB) exceeded 1GB limit.")
            print("[!!!] OS OOM-Killer triggered. Terminating process...")
            os._exit(1) # Immediate hard exit
        
        print(f"[SERVER] Received {len(request.entries)} entries. RAM Usage: {mem_mb:.2f} MB")
        return service_pb2.google_dot_protobuf_dot_empty__pb2.Empty()

def serve():
    # Use a larger pool so we can hit the limit faster with concurrency
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=20))
    service_pb2_grpc.add_BombServiceServicer_to_server(BombService(), server)
    
    SERVICE_NAMES = (
        service_pb2.DESCRIPTOR.services_by_name['BombService'].full_name,
        reflection.SERVICE_NAME,
    )
    reflection.enable_server_reflection(SERVICE_NAMES, server)
    
    server.add_insecure_port('[::]:50051')
    print("[*] Server started. Monitoring for 1GB Memory Limit...")
    server.start()
    server.wait_for_termination()

if __name__ == '__main__':
    serve()