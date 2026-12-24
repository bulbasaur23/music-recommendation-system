#!/usr/bin/env bash
# Installs ffmpeg (decodes AAC previews and uploads for librosa) on a GitHub runner.
# Normally takes seconds, but Ubuntu's mirror sometimes stalls and apt then waits without end:
# give up on a stuck attempt and start again, up to three times.
set -u
LIMIT="${APT_LIMIT:-150}" # seconds per apt command
OPTS=(-o Acquire::Retries=3 -o Acquire::http::Timeout=30 -o Acquire::https::Timeout=30)

for attempt in 1 2 3; do
  if sudo timeout -k 10 "$LIMIT" apt-get "${OPTS[@]}" update &&
    sudo timeout -k 10 "$LIMIT" apt-get "${OPTS[@]}" install -y --no-install-recommends ffmpeg; then
    exit 0
  fi
  echo "::warning::installing ffmpeg failed or stalled (attempt $attempt of 3)"
  sudo dpkg --configure -a # in case the install itself was cut off
done
echo "::error::ffmpeg could not be installed: Ubuntu's download server isn't answering. Run this job again later."
exit 1
