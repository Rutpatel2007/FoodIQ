#!/bin/sh
# Prepare the database, then start FoodIQ. Fails fast (production start-up checks) on an unsafe configuration.
set -e
python -m backend.app.maintenance bootstrap
python -m backend.app.maintenance upgrade
exec "$@"
