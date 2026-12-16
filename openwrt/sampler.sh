#!/bin/sh
umask 077
while :; do
    start=$(date +%s)
    /usr/bin/ucode /www/cgi-bin/lantern sample
    pause=$((10 + start - $(date +%s)))
    [ "$pause" -ge 1 ] && [ "$pause" -le 10 ] || pause=1
    sleep "$pause"
done
