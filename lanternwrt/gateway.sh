#!/bin/sh
umask 077
case "${SSH_ORIGINAL_COMMAND:-}" in
  'sh -s') exec /bin/sh /etc/dropbear/lanternwrt-status ;;
  lanternwrt-rpc) exec /usr/bin/ucode /etc/dropbear/lanternwrt-rpc.uc ;;
  lanternwrt-probe) exec /usr/bin/ucode /etc/dropbear/lanternwrt-probe.uc ;;
  *) exit 126 ;;
esac
