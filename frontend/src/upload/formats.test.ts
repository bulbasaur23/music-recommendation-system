import { ACCEPT_ALL, checkFile, FORMATS, UPLOAD_MAX_MB } from './formats'

import { audioFile } from '@/test/files'

const MB = 1024 * 1024
const fileOf = (bytes: number) => audioFile('song.mp3', bytes)

test('five formats, in the menu order, each with its extensions and MIME types', () => {
  expect(FORMATS.map((f) => f.label)).toEqual(['MP3', 'M4A / AAC', 'OGG / Opus', 'FLAC', 'WAV'])
  expect(FORMATS.find((f) => f.id === 'm4a')!.accept).toBe('.m4a,.aac,audio/mp4,audio/aac')
  for (const f of FORMATS) for (const part of f.accept.split(',')) expect(ACCEPT_ALL.split(',')).toContain(part)
})

test('checkFile: empty and over-the-limit files are refused before sending', () => {
  expect(UPLOAD_MAX_MB).toBe(25)
  expect(checkFile(fileOf(0))).toBe('That file is empty.')
  expect(checkFile(fileOf(25 * MB))).toBeNull()
  expect(checkFile(fileOf(25 * MB + 1))).toBe('That file is over 25 MB. Try a shorter clip or an MP3.')
  expect(checkFile(fileOf(3 * MB))).toBeNull()
})
