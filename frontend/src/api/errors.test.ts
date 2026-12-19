import { ApiError } from './client'
import { messageFor } from './errors'

const err = (code: string, message = `server says ${code}`, status = 400) => new ApiError(status, code, message)

test('uploads: their own words for size, expiry and a busy server', () => {
  expect(messageFor(err('too_large', 'That file is too big.', 413), 'upload')).toBe('That file is over 25 MB. Try a shorter clip or an MP3.')
  expect(messageFor(err('expired'), 'upload')).toBe('This upload has expired. Upload the file again to see its matches.')
  expect(messageFor(err('busy', 'x', 503), 'upload')).toBe('The server is busy analysing other songs. Try again in a minute.')
  expect(messageFor(err('bad_audio', "We couldn't read that file as audio. Try an MP3 or M4A."), 'upload')).toBe("We couldn't read that file as audio. Try an MP3 or M4A.")
  expect(messageFor(err('rate_limited', "That's a lot of songs at once. Wait a minute and retry.", 429), 'upload')).toBe("That's a lot of songs at once. Wait a minute and retry.")
})

test('songs and search keep the server message, except a busy server after its retries', () => {
  expect(messageFor(err('busy', 'x', 503), 'song')).toBe('The server is busy analysing other songs. Try again in a minute.')
  for (const code of ['itunes_unavailable', 'not_found', 'starting', 'expired', 'network'])
    expect(messageFor(err(code), 'song')).toBe(`server says ${code}`)
  expect(messageFor(err('not_found'), 'search')).toBe('server says not_found')
})

test('anything that is not an API error gets a plain fallback', () => {
  expect(messageFor(new TypeError('boom'), 'upload')).toBe('Something went wrong. Try again in a minute.')
})
