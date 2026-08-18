"""News/Sentiment Scout — Phase 2 data spine (P2_GATE.md).

scout.py is the single owner of news ingest: the only module that imports
news.sources and hits the network. analysis/* read via store.read_news() only.
"""
