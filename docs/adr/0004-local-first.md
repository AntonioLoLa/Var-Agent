# 0004. Local-first: Ollama, local embeddings, offline tests

**Status:** accepted

## Context

The project should run anywhere with `make up`, cost nothing per call, and never send
incident data to a third party. Tests should not need a GPU, a model or a network.

## Decision

- LLM: Ollama in Docker (`qwen2.5:7b` by default), using the GPU when the NVIDIA runtime
  is present.
- Embeddings: `all-MiniLM-L6-v2` baked into the image, FAISS index, with fallbacks to a
  hashing embedder and a numpy index.
- Tests: `FakeProvider` parses the same prompt format as the real model, and
  `HashingEmbedder` replaces the sentence-transformers model. Anything that needs the network
  is marked `network` and deselected in CI.
- Every fallback logs a warning. The eval never falls back: a report must name the model it
  measured.

## Consequences

- No API keys or per-call cost; the stack runs offline once images and models are pulled
  (about 7 GB).
- Quality is bounded by what runs on a consumer GPU. A hosted frontier model would likely
  score higher; the provider interface (`llm/base.py`) keeps that a one-class change.
