#!/bin/sh
# Run interactively once as the NAS administrator. Subsequent deploys use a
# restricted key, two exact sudo commands and root-owned copies of the helpers.
set -eu
PATH=/usr/sbin:/usr/bin:/sbin:/bin:/usr/local/bin:/var/packages/Python3/target/bin
export PATH
umask 077
here=$(cd "$(dirname "$0")" && pwd -P)
lib=/usr/local/libexec/mymanito-deploy
policy=/etc/sudoers.d/mymanito-deploy
die() { echo "Setup failed: $*" >&2; exit 1; }

if [ "${1:-}" = --system ]; then
    [ "$(id -u)" = 0 ] && [ "${SUDO_USER:-}" = taek00 ] || die 'run setup as the configured DSM administrator'
    python3 -I -c 'import tarfile' || die 'install Python 3 on the NAS first'
    [ -d /etc/sudoers.d ] || die 'the system sudoers.d directory is required'
    for dir in /usr/local/libexec "$lib"; do
        if [ ! -e "$dir" ]; then mkdir -m 755 "$dir"; fi
        mode=$(stat -c %a "$dir")
        [ ! -L "$dir" ] && [ -d "$dir" ] && [ "$(stat -c %u "$dir")" = 0 ] &&
            [ "$((0$mode & 022))" = 0 ] ||
            die "expected a root-owned directory writable only by root at $dir"
    done
    if [ -e "$policy" ] || [ -L "$policy" ]; then
        [ ! -L "$policy" ] && grep -qxF '# Managed by MyManito NAS deployment' "$policy" ||
            die "another sudoers configuration exists at $policy"
    fi
    work=$(mktemp -d "$lib/.install.XXXXXXXX")
    policy_stage=$(mktemp -d /etc/sudoers.d/.mymanito.XXXXXXXX)
    fragment="$policy_stage/new"
    restore_policy=0
    finish_install() {
        rc=$?
        trap - EXIT HUP INT TERM
        if [ "$restore_policy" = 1 ]; then
            if [ -f "$policy_stage/previous" ]; then
                mv -f "$policy_stage/previous" "$policy"
            else
                rm -f "$policy"
            fi
        fi
        rm -rf "$work" "$policy_stage"
        exit "$rc"
    }
    trap finish_install EXIT
    trap 'exit 1' HUP INT TERM
    cp "$here/deploy_nas.py" "$here/deploy_nas.sh" "$work/"
    cp "$here/nas_deploy_entry.sh" "$work/run"
    chmod 644 "$work/deploy_nas.py" "$work/deploy_nas.sh"
    chmod 755 "$work/run"
    {
        echo '# Managed by MyManito NAS deployment'
        echo "Defaults!$lib/run !requiretty"
        echo "taek00 ALL=(root) NOPASSWD: $lib/run check, $lib/run deploy"
    } > "$fragment"
    chmod 440 "$fragment"
    if command -v visudo >/dev/null; then
        visudo -cf "$fragment" >/dev/null || die 'invalid deployment sudo rules'
    fi
    for file in deploy_nas.py deploy_nas.sh run; do mv -f "$work/$file" "$lib/$file"; done
    if [ -f "$policy" ]; then cp -p "$policy" "$policy_stage/previous"; fi
    restore_policy=1
    mv -f "$fragment" "$policy"
    # Test the effective rule as the SSH user, ignoring any cached sudo login.
    # Keep this root shell alive to restore the policy even if sudo rejects it.
    sudo -u taek00 -- sudo -k -n "$lib/run" check </dev/null ||
        die 'the passwordless NAS check failed; see the error above. Reverting the deployment sudo rule.'
    restore_policy=0
    exit 0
fi

[ "$(id -un)" = taek00 ] || die 'use the configured DSM administrator'
[ -d "$HOME" ] && [ -w "$HOME" ] || die 'enable the DSM user home service and verify that the SSH account has a writable home'
read -r kind key comment < "$here/deploy.pub"
[ "$kind" = ssh-ed25519 ] && [ -n "$key" ] || die 'invalid deployment public key'
case "$key" in *[!A-Za-z0-9+/=]*) die 'invalid public key encoding';; esac
line="restrict,command=\"$lib/run\" $kind $key mymanito-deploy"
mkdir -p "$HOME/.ssh"
auth="$HOME/.ssh/authorized_keys"
touch "$auth"
chmod 700 "$HOME/.ssh"
chmod 600 "$auth"
if grep -F " $key" "$auth" | grep -vxF "$line" >/dev/null; then
    die 'this deployment key is already registered with different options'
fi
sudo /bin/sh "$here/install_nas.sh" --system
[ -x "$lib/run" ] || die "the SSH account cannot execute $lib/run"
if ! grep -qxF "$line" "$auth"; then printf '\n%s\n' "$line" >> "$auth"; fi
echo 'Registered the restricted MyManito deployment key.'
