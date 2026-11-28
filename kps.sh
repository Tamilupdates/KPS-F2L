#!/usr/bin/env bash
set -e

python3 update.py
exec python3 -m KPS
