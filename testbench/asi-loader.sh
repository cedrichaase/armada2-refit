# Sourced by the bench's plugin installers (scene/install, scene/bench-setup.sh,
# memdiff/install): ensure_asi_loader <exe dir> makes sure something in a bench clone
# loads the .asi files beside the game's executable, and says what. Never the player's
# install: the callers refuse any directory that is not an a2test clone.
#
# - DxWrapper as the game ships it (Fleet Operations: Roots: dxwrapper.dll and its ini
#   beside the executable, behind its d3d8.dll stub in 5.0Z11 and d3dw.dll in 5.0Z12) and
#   Display8 not in its place: DxWrapper loads them itself with `[Plugins] LoadPlugins=1`,
#   set in the clone's dxwrapper.ini. The Ultimate ASI Loader as winmm.dll beside DxWrapper
#   kills Roots at start (c0000409, with no .asi at all: 5.0Z11 in FO-2, 5.0Z12 on the bench
#   2026-12-12), so it is never put there.
# - Otherwise, a clone with no winmm.dll (an Armada II install without the platform layer,
#   a Roots clone with Display8 in DxWrapper's place) gets the vendored Ultimate ASI Loader
#   (platform/vendor/STA2WidescreenPatch-1.0/winmm.dll; the bench launches with
#   winmm=n,b). Without it the plugin is silently never loaded.
# - A winmm.dll already there (the platform or asiloader layer's) is left alone.
ensure_asi_loader() {
    local dir="$1"
    local repo
    repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
    if [ -f "$dir/dxwrapper.dll" ] && [ -f "$dir/dxwrapper.ini" ] \
            && [ ! -e "$dir/d3d8.dll.a2display-backup" ]; then
        if grep -qE '^LoadPlugins *= *1' "$dir/dxwrapper.ini"; then
            echo "ASI loader: DxWrapper loads the .asi files (LoadPlugins=1 already)"
        else
            sed -i 's/^\(LoadPlugins *= *\)0/\11/' "$dir/dxwrapper.ini"
            grep -qE '^LoadPlugins *= *1' "$dir/dxwrapper.ini" || {
                echo "ASI loader: no LoadPlugins key in $dir/dxwrapper.ini to set" >&2
                return 1
            }
            echo "ASI loader: DxWrapper loads the .asi files ([Plugins] LoadPlugins=1 in the clone's dxwrapper.ini)"
        fi
        return 0
    fi
    if [ -n "$(find "$dir" -maxdepth 1 -iname winmm.dll -print -quit)" ]; then
        echo "ASI loader: winmm.dll already in $dir"
        return 0
    fi
    cp "$repo/platform/vendor/STA2WidescreenPatch-1.0/winmm.dll" "$dir/winmm.dll"
    echo "ASI loader: put the vendored Ultimate ASI Loader into $dir (winmm.dll)"
}
