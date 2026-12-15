"""Lore retrieval: the background an NPC draws on, found by meaning and filtered by who may know it.

`chunks` cuts the case's lore into sections, `index` keeps their vectors and searches them, and
`retrieval` decides whether to search at all, judges the hits and retries with a better query.
"""
