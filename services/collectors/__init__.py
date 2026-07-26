"""Protocol collectors. Each listens on its wire protocol and forwards raw
messages to python-ingest over HTTP, so all normalization stays centralized.
Collectors intentionally do not import the parser library or touch a database.
"""
