#!/bin/zsh
set -e
cd "${0:A:h}"
source .venv/bin/activate
cd mygame
evennia stop
