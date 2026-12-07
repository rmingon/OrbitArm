#!/bin/sh
# Turn render/frames/*.png into the files used by the README.
set -e
cd "$(dirname "$0")/.."
mkdir -p media

# full quality video, 30 fps
ffmpeg -loglevel error -y -framerate 30 -i render/frames/%04d.png \
  -c:v libx264 -crf 17 -preset slow -pix_fmt yuv420p -movflags +faststart media/orbitarm.mp4

# README gif: 20 fps, 720 px wide, one palette for the whole clip
ffmpeg -loglevel error -y -framerate 30 -i render/frames/%04d.png \
  -vf "fps=20,scale=720:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle" \
  media/orbitarm.gif

# stills: home pose and fully exploded
cp render/frames/0000.png media/hero.png
cp render/frames/0300.png media/exploded.png
ls -lh media
