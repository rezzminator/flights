#!/usr/bin/env bash
# Sourced by codex-render.sh and opencode-render.sh: `engine-sync global` run against a throwaway home whose Claude
# config enables this checkout's plugin, and the write or the check of what the caller took from that home.
# A caller sets `engine` (the folder under plugins/flights the render ships in), sources this from the repository root,
# copies the renders into $tmp/render/{folder}, then calls render_finish MODE FOLDER...
# Needs engine-sync on PATH; a missing one fails, never skips. Exits 2 when the render itself fails.
plugin=$(pwd -P)/plugins/flights
out=$plugin/$engine
command -v engine-sync >/dev/null || { echo "ERROR engine-sync is not on PATH: it renders the $engine files"; exit 2; }
tmp=$(mktemp -d) || { echo "ERROR cannot create a scratch directory"; exit 2; }
trap 'rm -rf "$tmp"' EXIT
home=$tmp/home
config=$home/.claude
mkdir -p "$config/agents" "$config/plugins" "$home/codex" "$tmp/render" || { echo "ERROR cannot lay out $home"; exit 2; }
# managedBy "flights" writes `# managed-by: flights` under each file's header: the installers' ownership marker.
printf '%s\n' '{"version":1,"machine":{"managedBy":"flights","plugins":["flights"]}}' > "$config/engine-sync.json"
echo '{"enabledPlugins":{"flights@professor":true}}' > "$config/settings.json"
python3 -c 'import json, sys; json.dump({"version": 2, "plugins": {"flights@professor": [{"scope": "user", "installPath": sys.argv[1]}]}}, open(sys.argv[2], "w"))' \
  "$plugin" "$config/plugins/installed_plugins.json" || { echo "ERROR cannot write the plugin record"; exit 2; }
if ! env -u CODEX_HOME -u XDG_CONFIG_HOME -u XDG_DATA_HOME -u XDG_STATE_HOME -u XDG_CACHE_HOME HOME="$home" CLAUDE_CONFIG_DIR="$config" \
    engine-sync global --home "$home" --claude-config-dir "$config" --codex-home "$home/codex" > "$tmp/global.log" 2>&1; then
  echo "ERROR engine-sync global failed ($(engine-sync version 2>&1)):"; tail -n 20 "$tmp/global.log"; exit 2
fi

render_finish() { # MODE FOLDER...: `check` compares $tmp/render's folders with the shipped ones, else they replace them
  local mode=$1 folder fail=0 count
  shift
  count=$(find "$tmp/render" -type f | wc -l | tr -d ' ')
  if [ "$mode" = check ]; then
    for folder in "$@"; do
      while IFS= read -r line; do echo "FAIL plugins/flights/$engine: $line"; fail=1; done < <(diff -rq "$tmp/render/$folder" "$out/$folder" 2>&1)
    done
    [ $fail -eq 0 ] && echo "PASS $engine render: $count files current" \
      || echo "fix: scripts/$engine-render.sh (rendered with $(engine-sync version 2>&1))"
    exit $fail
  fi
  for folder in "$@"; do
    rm -rf "${out:?}/$folder" && mkdir -p "$out" && cp -R "$tmp/render/$folder" "$out"/ || { echo "ERROR cannot write $out/$folder"; exit 2; }
  done
  echo "wrote $count files to plugins/flights/$engine"
}
