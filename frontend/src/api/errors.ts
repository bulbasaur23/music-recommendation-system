import { TOO_LARGE } from '@/upload/formats'
import { ApiError } from './client'

/** What the page says when something fails. The server's message is kept unless the page
 *  knows better: what an upload needs, and "busy" after the automatic retries. */
export function messageFor(error: unknown, about: 'search' | 'song' | 'upload'): string {
  if (!(error instanceof ApiError)) return 'Something went wrong. Try again in a minute.'
  if (error.code === 'busy') return 'The server is busy analysing other songs. Try again in a minute.'
  if (about === 'upload' && error.code === 'too_large') return TOO_LARGE
  if (about === 'upload' && error.code === 'expired') return 'This upload has expired. Upload the file again to see its matches.'
  return error.message
}
