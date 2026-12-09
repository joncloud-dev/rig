_rig_west_complete() {
    local current="${COMP_WORDS[COMP_CWORD]}" names
    if [[ $COMP_CWORD == 1 ]]; then
        COMPREPLY=( $(compgen -W 'build flash update status diff topdir manifest rig-build rig-check rig-doctor rig-logs' -- "$current") )
    elif [[ $COMP_CWORD == 2 && ${COMP_WORDS[1]} == rig-build ]]; then
        names=$(west rig-build --json 2>/dev/null | python3 -c '
import json, sys
names = json.load(sys.stdin)
short = [name.rsplit(".", 1)[-1] for name in names]
print(*names, *(name for name in short if short.count(name) == 1))
' 2>/dev/null) || return
        COMPREPLY=( $(compgen -W "$names" -- "$current") )
    fi
}
complete -o default -F _rig_west_complete west
