# Shared by the hooks: find a working Python 3 on Windows (Git Bash), Linux or macOS.
# On Windows, "python3" can be a Store alias that does nothing, so each
# candidate is tested before use.
govkit_python() {
  for candidate in python3 python "py -3"; do
    if $candidate -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >/dev/null 2>&1; then
      echo "$candidate"
      return 0
    fi
  done
  echo "govkit hook: no Python 3.9+ found; install Python to push from this clone." >&2
  return 1
}
