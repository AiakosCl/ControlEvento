#!/bin/sh
set -eu

project_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$project_dir"

if [ ! -x .venv/bin/python ]; then
    printf '%s\n' 'Falta .venv. Ejecuta python3 -m venv .venv y .venv/bin/python -m pip install -r requirements.txt.' >&2
    exit 1
fi

if [ "$#" -eq 0 ]; then
    set -- runserver 127.0.0.1:8000
fi

export DJANGO_DEBUG=1
export DJANGO_SETTINGS_MODULE=config.settings
export SQLITE_PATH="$project_dir/db.sqlite3"
exec .venv/bin/python manage.py "$@"
