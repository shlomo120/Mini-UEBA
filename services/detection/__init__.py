"""Detection & correlation engine for the Mini UEBA platform.

Operates on normalized CanonicalEvent objects (from services/common/canonical.py)
— decoupled from ClickHouse so it is fast to run and trivial to unit-test. In
production, python-api/detection workers feed it events queried from ClickHouse;
in tests, events are constructed directly or via the parsers.

Design principles (from the current tool, preserved): every alert is
evidence-based and explainable — you can always see WHICH events fired a rule and
WHY. No query language; rules are concrete, named, and ported 1:1 from
runDetection() (A1-R1), then made source-aware.
"""
