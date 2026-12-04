#!/bin/sh
# OpenSSH forced command and the only commands authorized in sudoers.
set -eu
PATH=/usr/sbin:/usr/bin:/sbin:/bin:/usr/local/bin:/var/packages/ContainerManager/target/usr/bin:/var/packages/Docker/target/usr/bin:/var/packages/Python3/target/bin
export PATH
lib=/usr/local/libexec/mymanito-deploy
project=/volume2/docker/mymanito
if [ "$(id -u)" != 0 ]; then
    case "${SSH_ORIGINAL_COMMAND:-}" in
        check|deploy) exec sudo -n "$lib/run" "$SSH_ORIGINAL_COMMAND";;
        *) echo 'This key accepts only check or deploy.' >&2; exit 1;;
    esac
fi
[ "$#" = 1 ] || exit 1
case "$1" in
    check) exec /bin/sh "$lib/deploy_nas.sh" "$project" --check;;
    deploy)
        umask 077
        stage=$(mktemp -d /tmp/mymanito-deploy.XXXXXXXX)
        trap 'rm -rf "$stage"' EXIT
        trap 'exit 1' HUP INT TERM
        (umask 022; python3 -I "$lib/deploy_nas.py" --unpack "$stage")
        /bin/sh "$lib/deploy_nas.sh" "$project" "$stage" </dev/null
        ;;
    *) exit 1;;
esac
