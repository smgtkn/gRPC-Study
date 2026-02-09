import grpc
import service_pb2
import service_pb2_grpc
import time

def check_health():
    channel = grpc.insecure_channel('localhost:50051')
    stub = service_pb2_grpc.BombServiceStub(channel)
    
    print("Monitoring Server Health (Press Ctrl+C to stop)...")
    while True:
        start = time.time()
        try:
            # Send a tiny, legitimate request
            stub.SendLogs(service_pb2.LogRequest(entries=["health_check"]), timeout=1)
            latency = (time.time() - start) * 1000
            print(f"[HEALTHY] Response in {latency:.2f}ms")
        except grpc.RpcError as e:
            print(f"[CRITICAL] Server Unresponsive! Error: {e.code()} (Latency: {(time.time()-start)*1000:.2f}ms)")
        
        time.sleep(1)

if __name__ == '__main__':
    check_health()