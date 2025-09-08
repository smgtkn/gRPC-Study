# gRPC-Study

### gRPC-Starter
A minimal example of a gRPC server and gRPC client running locally.
Shows two variants:
- Insecure (no TLS): server and client communicate in plaintext.
- Secure (TLS): server and client communicate over an encrypted channel.

For the TLS variant, certificates are generated manually with OpenSSL and used directly by the server and client.

### gRPC-Containers
A demo where the server and client each run inside their own Docker containers.

- The containers talk to each other over gRPC using TLS for encryption.
- Instead of using a self-signed server certificate, this setup introduces a Certificate Authority (CA):
    - A CA certificate is created once and acts as a trust anchor.
    - The server’s certificate is signed by the CA.
    - The client only needs to trust the CA, not the specific server cert.
- This design makes it easy to rotate server certificates without updating every client, scale to multiple servers, all trusted by the same CA and extend to mutual TLS (mTLS) by also issuing client certificates from the same CA.