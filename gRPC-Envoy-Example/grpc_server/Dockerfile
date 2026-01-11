# grpc_server/Dockerfile
FROM python:3.9-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the protobuf file and generate Python code
COPY hello.proto .
RUN python -m grpc_tools.protoc -I. --python_out=. --grpc_python_out=. hello.proto

# Copy the server implementation
COPY server.py .

# Expose the port the gRPC server will run on
EXPOSE 50051

# Command to run the server
CMD ["python", "server.py"]