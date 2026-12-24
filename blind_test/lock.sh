#!/bin/sh
# Fixes the rules, lists and judge: one hash a file, and the hash of that file is the number to publish.   lock.sh | lock.sh check
cd "$(dirname "$0")"
[ "$1" = check ] && { sha256sum -c --quiet LOCK.sha256 && echo "unchanged"; exit; }
sha256sum RULES.md LIST1.tsv LIST2.tsv make_list.py order.py CARD_TEMPLATE.py judge/*.py judge/*.sh judge/*.cc judge/*.v > LOCK.sha256; sha256sum LOCK.sha256
