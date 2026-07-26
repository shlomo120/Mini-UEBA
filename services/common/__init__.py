"""Shared library for the Mini UEBA Python services.

Holds the canonical event model, id/dedup helpers, config, and thin database
clients used by python-ingest (and, later, python-api and the detection workers).
Nothing here talks to the network on import — clients are constructed lazily.
"""
