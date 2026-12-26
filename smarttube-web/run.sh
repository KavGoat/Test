#!/bin/sh
# YouTube changes often: get the newest yt-dlp at every start (keeps the old one if offline)
pip install --no-cache-dir -q -U "yt-dlp[default]" || true
exec python app.py
