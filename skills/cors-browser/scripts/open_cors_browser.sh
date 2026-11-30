#!/usr/bin/env bash
# open_cors_browser.sh
# ----------------------------------------------------------------------------
# Launch a DEDICATED browser instance with web security (same-origin policy /
# CORS) DISABLED, for LOCAL DEVELOPMENT AND TESTING ONLY.
#
# ⚠  SECURITY: this turns off the browser's same-origin protections. Use it only
#    against your own local dev/test services. Do NOT log into sensitive accounts
#    or browse the public web in this instance.
#
# Launch method: invoke the browser binary directly with the flags, e.g.
#   "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
#     --disable-web-security --disable-site-isolation-trials \
#     --user-data-dir="/tmp/chrome-cors"
#
# Why the binary (not `open -na --args`): when the browser is already running
# with its default profile, `open -na --args ...` may attach to the existing
# instance and silently ignore the flags. Launching the binary with its own
# --user-data-dir reliably spawns a fresh, flag-honoring instance.
#
# Key detail: modern Chromium ignores --disable-web-security unless a separate
# --user-data-dir is supplied; this script always sets one.
# ----------------------------------------------------------------------------
set -euo pipefail

PROG="$(basename "$0")"

# ---- defaults (overridable by env or flags) ---------------------------------
PROFILE_ROOT="${CORS_PROFILE_ROOT:-/tmp}"
PROFILE_NAME="${CORS_PROFILE_NAME:-chrome-cors}"
BROWSER="${CORS_BROWSER:-}"
OPEN_URL=""
INSECURE_CERTS=0
DRY_RUN=0

usage() {
  cat <<EOF
Usage: $PROG [options] [url]

Open a dedicated browser instance with web security (CORS / same-origin policy)
DISABLED, for local frontend development and testing. Launches the browser
binary directly (not via 'open'), so flags reliably take effect.

IMPORTANT: This bypasses the browser's same-origin security model. Use ONLY for
local dev/test against your own services. Do NOT log into sensitive accounts or
browse the public web in this instance.

Options:
  -b, --browser NAME    Browser: chrome | chromium | edge | brave | vivaldi | arc
                        (default: auto-detect, prefers Chrome). Overrides \$CORS_BROWSER.
  -p, --profile NAME    user-data-dir leaf name (default: chrome-cors / \$CORS_PROFILE_NAME).
                        Full dir = \$CORS_PROFILE_ROOT/<name> (default root: /tmp).
  -u, --url URL         Page to open (default: about:blank). A bare positional
                        argument is also treated as the URL.
      --insecure        Also pass --ignore-certificate-errors (self-signed local certs).
      --dry-run         Print the command that would run, then exit.
  -h, --help            Show this help.

Environment:
  CORS_BROWSER          Default browser (same as -b).
  CORS_PROFILE_NAME     Default profile name (same as -p).
  CORS_PROFILE_ROOT     Base dir for profiles (default: /tmp).

Examples:
  $PROG                               # open cross-domain browser (blank page)
  $PROG http://localhost:5173         # open a local Vite/dev page
  $PROG -b edge https://localhost:3000
  $PROG -p siteA http://localhost:8080 # separate isolated profile (/tmp/siteA)
  $PROG --dry-run http://localhost:8080  # just show the launch command
EOF
}

# ---- arg parsing ------------------------------------------------------------
while [ $# -gt 0 ]; do
  case "$1" in
    -b|--browser) BROWSER="${2:-}"; shift 2;;
    -p|--profile) PROFILE_NAME="${2:-}"; shift 2;;
    -u|--url)     OPEN_URL="${2:-}"; shift 2;;
    --insecure)   INSECURE_CERTS=1; shift;;
    --dry-run)    DRY_RUN=1; shift;;
    -h|--help)    usage; exit 0;;
    --)           shift; [ $# -gt 0 ] && OPEN_URL="$1"; break;;
    -*)           echo "$PROG: unknown option: $1" >&2; usage >&2; exit 2;;
    *)            OPEN_URL="${OPEN_URL:-$1}"; shift;;
  esac
done

[ -z "${OPEN_URL}" ] && OPEN_URL="about:blank"

# ---- browser resolution (macOS app bundles) ---------------------------------
# candidate format: "<open-name>|<app-path>"
CANDIDATES=(
  "Google Chrome|/Applications/Google Chrome.app"
  "Chromium|/Applications/Chromium.app"
  "Microsoft Edge|/Applications/Microsoft Edge.app"
  "Brave Browser|/Applications/Brave Browser.app"
  "Vivaldi|/Applications/Vivaldi.app"
  "Arc|/Applications/Arc.app"
)

short_to_open() {
  case "$1" in
    chrome|google-chrome) echo "Google Chrome";;
    chromium)             echo "Chromium";;
    edge)                 echo "Microsoft Edge";;
    brave)                echo "Brave Browser";;
    vivaldi)              echo "Vivaldi";;
    arc)                  echo "Arc";;
    *)                    echo "$1";;
  esac
}

# Resolve the executable inside an app bundle. Prefer CFBundleExecutable; fall
# back to the bundle's base name (matches all common Chromium browsers).
binary_of() {
  local app_path="$1" exe bin
  exe="$(defaults read "$app_path/Contents/Info" CFBundleExecutable 2>/dev/null || true)"
  [ -z "$exe" ] && exe="$(basename "$app_path" .app)"
  bin="$app_path/Contents/MacOS/$exe"
  if [ -x "$bin" ]; then echo "$bin"; return 0; fi
  return 1
}

resolve_binary() {
  local want_open p c name path bin
  if [ -n "$BROWSER" ]; then
    want_open="$(short_to_open "$BROWSER")"
    p="/Applications/${want_open}.app"
    if [ -d "$p" ]; then
      bin="$(binary_of "$p" || true)"
      [ -n "$bin" ] && { echo "$want_open|$bin"; return 0; }
      echo "$PROG: found $p but could not resolve its executable." >&2; exit 3
    fi
    echo "$PROG: requested browser '$BROWSER' not found at: $p" >&2; exit 3
  fi
  for c in "${CANDIDATES[@]}"; do
    name="${c%%|*}"; path="${c##*|}"
    if [ -d "$path" ]; then
      bin="$(binary_of "$path" || true)"
      [ -n "$bin" ] && { echo "${name}|${bin}"; return 0; }
    fi
  done
  echo "$PROG: no supported browser found in /Applications." >&2
  echo "       Install one of: Google Chrome, Chromium, Edge, Brave, Vivaldi, Arc," >&2
  echo "       or pass -b <name> pointing to an installed browser." >&2
  exit 4
}

if [ "$(uname)" != "Darwin" ]; then
  echo "$PROG: this launcher is macOS-only (resolves the .app binary). On Linux/WSL" >&2
  echo "       invoke the browser binary directly with the same flags:" >&2
  echo "         <browser> --disable-web-security --disable-site-isolation-trials \\" >&2
  echo "                   --user-data-dir=/tmp/chrome-cors [url]" >&2
  exit 5
fi

RESOLVED="$(resolve_binary)"
APP_NAME="${RESOLVED%%|*}"
BINARY="${RESOLVED##*|}"

# ---- profile / user-data-dir ------------------------------------------------
DATA_DIR="$PROFILE_ROOT/$PROFILE_NAME"
mkdir -p "$DATA_DIR"

# ---- assemble flags ---------------------------------------------------------
ARGS=(
  --disable-web-security
  --disable-site-isolation-trials
  --user-data-dir="$DATA_DIR"
)
[ "$INSECURE_CERTS" -eq 1 ] && ARGS+=(--ignore-certificate-errors)
ARGS+=("$OPEN_URL")

# ---- launch -----------------------------------------------------------------
if [ "$DRY_RUN" -eq 1 ]; then
  # Quote the binary path if it contains spaces, for a copy-pasteable command.
  printf '[dry-run] "%s" %s\n' "$BINARY" "${ARGS[*]}"
  exit 0
fi

echo "Launching $APP_NAME (binary) with web security DISABLED"
echo "  binary:  $BINARY"
echo "  profile: $DATA_DIR"
echo "  url:     $OPEN_URL"
echo "  [!] same-origin policy is OFF -- local dev/test only."
# Detach so the script returns immediately and the browser keeps running.
nohup "$BINARY" "${ARGS[@]}" >/dev/null 2>&1 &
disown 2>/dev/null || true
echo "Done. Close this window when you are finished; it is not your normal browser."
