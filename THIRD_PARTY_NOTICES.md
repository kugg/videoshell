# Sources and acknowledgements

Videoshell is distributed under the GNU General Public License version 3;
see [LICENSE](LICENSE). Keep this notice and the corresponding sources with
redistributions. External executables and libraries retain their own licenses.

* **[luluxxxxx/video-loops](https://github.com/luluxxxxx/video-loops/tree/46f207f4eedc707e9b35cc55e0c01cc1ac76ec81)**
  by luluxXX, GPLv3. Credit for the bidirectional optical-flow seam technique.
  Videoshell adaptation, 2026-12-14: `loops/flow.cpp` and `loops/pipeline.py`
  replace interactive, filesystem-based handling with a streamed RGB pair
  filter, a rotated frame range and a small set of OpenCV methods. No static
  DeepMatching/DeepFlow executables or upstream example media are included.
* **[Ryan Fox's retread](https://github.com/ryanfox/retread)** inspired the use
  of frame similarity. The archived upstream has no explicit license in its
  tree. No retread source is included. The new selector compares a bounded
  window of luminance gradients, intensity and motion around a target span.
* **[NapoleonWils0n/ffmpeg-scripts](https://github.com/NapoleonWils0n/ffmpeg-scripts)**
  (BSD 3-Clause) informed earlier shell workflows. No copy of that script
  collection is distributed. Scene detection here invokes FFmpeg directly.
* The hue-preserving ordered dither acknowledges the ISF effect credited to
  Hugh Kennedy and David Lublin. The shader calculates its own Bayer ranks;
  no ISF code, matrix images, glyph atlas or event artwork is included.
* [OpenCV](https://github.com/opencv/opencv/tree/4.11.0) and
  [opencv_contrib](https://github.com/opencv/opencv_contrib/tree/4.11.0)
  provide image processing and optical flow. Consult their license files and
  module notices before distributing a linked binary. The source recipe in
  this project fetches these dependencies separately.
* [FFmpeg](https://ffmpeg.org/legal.html) and [POV-Ray](https://www.povray.org/)
  are external programs. Their builds and bundled resources have separate terms.
  No renderer binaries, fonts, client media or historical Git trees are bundled.
* The optional HD120 game builder uses the external `rsvg-convert` program from
  [librsvg](https://wiki.gnome.org/Projects/LibRsvg) to rasterize SVG effects.
  No librsvg binary, game source, or game assets are bundled.
