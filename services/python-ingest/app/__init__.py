"""python-ingest — the single front door that turns raw source data into
normalized canonical events. File upload, webhook, and syslog all converge on
the same parser registry, ClickHouse writer, and Postgres job tracking here.
"""
