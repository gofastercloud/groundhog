# Minimal non-interactive bootstrap environment (sourced by all zsh invocations,
# including Mosh/SSH non-interactive commands and SCP/SFTP; must emit no output).
typeset -U path PATH
[[ -d /usr/local/bin ]] && path=(/usr/local/bin $path)
path=(/opt/homebrew/bin $path)

# Ensure a UTF-8 locale for tools such as mosh-server and tmux when SSH/Mosh
# starts with an unset or bare C/POSIX locale.
case "${LC_ALL:-}:${LC_CTYPE:-}:${LANG:-}" in
  *[Uu][Tt][Ff]-8*|*[Uu][Tt][Ff]8*) ;;
  *)
    [[ "${LANG:-}" == "C" || "${LANG:-}" == "POSIX" ]] && unset LANG
    export LANG="${LANG:-en_US.UTF-8}"
    ;;
esac
