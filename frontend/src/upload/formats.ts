/** The audio formats the Upload menu offers. Each one is proven to decode through the
 *  server's ffmpeg loader (`backend/tests/test_audio_loading.py`) before it is listed. */
export const FORMATS = [
  { id: 'mp3', label: 'MP3', accept: '.mp3,audio/mpeg' },
  { id: 'm4a', label: 'M4A / AAC', accept: '.m4a,.aac,audio/mp4,audio/aac' },
  { id: 'ogg', label: 'OGG / Opus', accept: '.ogg,.opus,audio/ogg,audio/opus' },
  { id: 'flac', label: 'FLAC', accept: '.flac,audio/flac' },
  { id: 'wav', label: 'WAV', accept: '.wav,audio/wav,audio/x-wav' },
] as const

export type Format = (typeof FORMATS)[number]

export const ACCEPT_ALL = FORMATS.map((f) => f.accept).join(',')

/** The server's default `upload_max_mb`. The server still answers 413 `too_large` if the
 *  two ever differ, and that answer gets the same message. */
export const UPLOAD_MAX_MB = 25

export const TOO_LARGE = `That file is over ${UPLOAD_MAX_MB} MB. Try a shorter clip or an MP3.`

/** Why this file can't be sent, or null when it can. Checked before uploading anything. */
export function checkFile(file: File): string | null {
  if (file.size === 0) return 'That file is empty.'
  if (file.size > UPLOAD_MAX_MB * 1024 * 1024) return TOO_LARGE
  return null
}
