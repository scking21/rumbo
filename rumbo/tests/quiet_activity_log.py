"""Imported by tests that run hooks without their own log directory, so those runs stay out of ~/.rumbo/log."""
import os

os.environ.setdefault("RUMBO_LOG", "0")
