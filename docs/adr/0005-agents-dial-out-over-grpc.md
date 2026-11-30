# ADR-0005: Agents dial out to the controller over gRPC

**Status:** Accepted · 2026-11-30

## Context
Load agents run on laptops, on-prem data centres, Kubernetes and cloud VMs, often behind NAT or firewalls that block inbound connections.

## Decision
Agents open a **bidirectional gRPC stream** *to* the controller (outbound only). Over that stream they register, receive plan slices, stream metric deltas every second and heartbeat. The connection uses TLS, with token-based agent enrolment.

## Consequences
Works across network boundaries with no inbound firewall rules. The controller is the single coordination point, and its HA story is deferred. It needs a protobuf contract and versioning.
