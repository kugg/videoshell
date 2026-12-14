# Rebuilding Videoshell

The supported target is Apple Silicon macOS with the system CGL framework.
Use a native terminal (`uname -m` should print `arm64`). Install Xcode command
line tools or Xcode. On a new Mac with native Homebrew, a starting point is:

```sh
brew install cmake python ffmpeg povray
```

Check that FFmpeg includes `libx264`, `prores_ks`, MJPEG and AAC; some package
variants omit encoders. Keep existing working installations during migration.
The launcher prefers `/opt/homebrew/bin` on Apple Silicon, ignores user Python
packages and accepts `VIDEOSHELL_PYTHON` pointing to an ARM-capable Python 3.11+.
It does not change the invoking shell. `bin/videoshell doctor --strict` reports
missing or Intel-only tools on Apple Silicon, including the optional raytracer.
`make verify` runs tests then this strict check.

## OpenCV

Use one of these paths in a fresh checkout. CMake caches the choice in `build/`.

1. **Installed 4.11.0:** `make build`. For an unusual prefix set `OpenCV_DIR` to
   the directory containing `OpenCVConfig.cmake`. `core`, `imgproc`, `video` and
   `optflow` are required. The last module is in opencv_contrib. The generic
   `opencv` formula may resolve to a different ABI.
2. **Pinned sources:** review `scripts/opencv.sh`, then `sh scripts/opencv.sh`.
   It downloads exact Git revisions for both upstream projects, verifies each
   fetched object ID and installs a static build into `.deps/install` with two
   parallel jobs. It refuses to overwrite an existing `.deps`. Run `make build`
   and confirm the printed OpenCV path points into that directory. Only the
   source option needs the extra downloads, storage and compile time.
   FFmpeg decodes the movie. The pinned OpenCV build disables optional image
   codecs such as OpenEXR to avoid importing unrelated host libraries.

`make bootstrap` configures only. The Apple preset sets the target architecture
explicitly. `make test` builds and runs the CLI against generated clips in
temporary directories. POV-Ray tests skip if it isn't installed. `make demo`
writes a fresh demo directory. No build step installs into the user's bin path.

## Distribution rehearsal

Run `make rehearse` to compare Git-visible paths against the reviewed source list,
copy just that list to a temporary directory, configure with a fresh home and
build and test there. For a cold build with pinned source downloads use
`python3 -I -B scripts/rehearse.py --pinned`. Review unexpected files instead of
adding directories wholesale. Both runs discard only their temporary copies.
The tested baseline uses the OpenCV 4.11.0 API, FFmpeg 7.1.1, Python 3.13 and
the macOS 26.5 SDK. This recipe targets repeatable behavior; compilers, system
frameworks and encoders are host dependencies. Pixel and file hashes can differ
across SDK, GPU and codec versions.
