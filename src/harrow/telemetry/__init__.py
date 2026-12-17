"""Telemetry: what happened in each turn and how long each step took, kept on the player's machine.

`store` keeps it in `telemetry.sqlite` next to the saves: the sessions, the game's events and the
OpenTelemetry spans of the turn graph and the model calls. Nothing is ever sent anywhere.
"""
