#!/usr/bin/env python3
"""Arranca la API con la base aislada del ensayo de recuperación."""

import os
import sys

import uvicorn

sys.path.insert(0, "/opt/servicedesk")
os.environ["SERVICEDESK_DB_NAME"] = "servicedesk_recovery"
uvicorn.run("main:app", host="127.0.0.1", port=18000)
