# Distributed Consensus Engine: Paxos and PBFT

## Objective

This project implements a resilient distributed state machine replication system using two consensus protocols:

1. Paxos for crash fault tolerance.
2. PBFT for Byzantine fault tolerance.

The system is containerized using Docker Compose and consists of five replica nodes, one client simulator, and one adversary node.

## Architecture

The architecture contains:

- 5 replica nodes: node1, node2, node3, node4, node5
- 1 client container
- 1 adversary container
- Docker bridge network
- Append-only ledger files stored in the logs directory

Each node runs as an independent FastAPI service and communicates with other nodes using HTTP endpoints.

## Consensus Modes

### Mode A: Paxos

Paxos is used for crash fault tolerance. The leader acts as proposer and initiates the Prepare, Promise, Accept, Accepted, and Commit phases.

With five nodes, the majority quorum is three. Therefore, the system can tolerate up to two crashed nodes.

### Mode B: PBFT

PBFT is used for Byzantine fault tolerance. The primary sends Pre-Prepare messages, replicas exchange Prepare messages, and nodes commit after receiving enough valid Commit messages.

For this implementation:

- n = 5
- f = 1
- PBFT quorum = 2f + 1 = 3

RSA signatures and SHA-256 digests are used to detect tampered or forged messages.

## Leader Election

A deterministic bully-style leader election mechanism is used. Each node checks peer health and selects the highest alive node ID as the leader.

Example:

- If node5 is alive, node5 is leader.
- If node5 fails, node4 becomes leader.
- If node4 also fails, node3 becomes leader.

## Project Structure

```text
distributed-consensus-engine/
├── src/
│   ├── node.py
│   ├── client.py
│   ├── adversary.py
│   ├── crypto_utils.py
│   ├── config.py
│   └── __init__.py
├── tests/
│   └── chaos_test.sh
├── logs/
├── keys/
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── README.md