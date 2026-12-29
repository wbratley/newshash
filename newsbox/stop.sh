#!/usr/bin/env bash
# Stop the newsbox spectrum-news service.
cd "$(dirname "$0")"
if [ -f newsbox.pid ] && kill "$(cat newsbox.pid)" 2>/dev/null; then
    rm -f newsbox.pid
    echo "newsbox stopped"
else
    rm -f newsbox.pid
    echo "newsbox not running"
fi
