#!/bin/sh
# Optional, explicit source build. No brew changes or system-wide installation.
set +x
umask 077
set -eu
root=$(CDPATH= cd -P "$(dirname "$0")/.." && pwd)
prefix="$root/.deps"
if [ -e "$prefix" ] || [ -L "$prefix" ]; then
    printf '%s\n' 'Existing .deps directory. Reuse its install or build in a fresh checkout.' >&2
    exit 1
fi
mkdir "$prefix"
fetch() {
    repo=$1
    rev=$2
    git init -q "$prefix/$repo"
    git -C "$prefix/$repo" fetch -q --depth=1 --no-tags "https://github.com/opencv/$repo.git" "$rev"
    test "$(git -C "$prefix/$repo" rev-parse FETCH_HEAD)" = "$rev"
    git -C "$prefix/$repo" checkout -q --detach "$rev"
}
fetch opencv 31b0eeea0b44b370fd0712312df4214d4ae1b158
fetch opencv_contrib 0e5254ebf54d2aed6e7eaf6660bf3b797cf50a02
if [ "$(uname -s)" = Darwin ] && [ "$(sysctl -n hw.optional.arm64 2>/dev/null || :)" = 1 ]; then
    set -- -DCMAKE_OSX_ARCHITECTURES=arm64
else
    set --
fi
cmake --log-level=WARNING -S "$prefix/opencv" -B "$prefix/cv-build" "$@" \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$prefix/install" \
    -DCMAKE_RULE_MESSAGES=OFF -DCMAKE_INSTALL_MESSAGE=NEVER \
    -DOPENCV_EXTRA_MODULES_PATH="$prefix/opencv_contrib/modules" \
    -DBUILD_LIST=core,imgproc,video,optflow -DBUILD_SHARED_LIBS=OFF \
    -DOPENCV_PYTHON_SKIP_DETECTION=ON \
    -DBUILD_TESTS=OFF -DBUILD_PERF_TESTS=OFF -DBUILD_EXAMPLES=OFF \
    -DBUILD_opencv_apps=OFF -DBUILD_JAVA=OFF -DWITH_IPP=OFF \
    -DWITH_ITT=OFF -DWITH_OPENCL=OFF -DWITH_FFMPEG=OFF -DWITH_GSTREAMER=OFF \
    -DWITH_ADE=OFF -DWITH_PROTOBUF=OFF -DWITH_LAPACK=OFF -DWITH_EIGEN=OFF \
    -DWITH_OPENEXR=OFF -DWITH_OPENJPEG=OFF -DWITH_AVIF=OFF -DWITH_JASPER=OFF \
    -DWITH_TIFF=OFF -DWITH_JPEG=OFF -DWITH_WEBP=OFF -DWITH_PNG=OFF \
    -DWITH_OPENCLAMDBLAS=OFF -DWITH_OPENCLAMDFFT=OFF -DWITH_VTK=OFF
cmake --build "$prefix/cv-build" --parallel 2
cmake --install "$prefix/cv-build"
