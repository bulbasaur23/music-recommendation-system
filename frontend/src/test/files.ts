import { File as NodeFile } from 'node:buffer'

/** A file as the file picker would hand it over. Up to 64 KB it really holds `bytes`
 *  bytes, so it can be uploaded; bigger ones only report that size (for the size checks):
 *  never send those, the multipart length wouldn't add up. Node's File, so Node's
 *  FormData can send it. */
export function audioFile(name: string, bytes = 1024, type = 'audio/mpeg'): File {
  const real = Math.min(bytes, 64 * 1024)
  const file = new NodeFile([new Uint8Array(real)], name, { type }) as unknown as File
  if (bytes !== real) Object.defineProperty(file, 'size', { value: bytes })
  return file
}

/** For tests that upload: Node's fetch can't send jsdom's FormData ("Request body length
 *  does not match content-length header"), so swap in Node's own FormData for this test
 *  (it comes out of a Response, the one place Node exposes it). Not global in the setup:
 *  React builds `new FormData(form)` on every form submit, which Node's FormData refuses.
 *  Handlers read the body with request.text(). Undone by `vi.unstubAllGlobals()`. */
export async function sendFormDataLikeNode() {
  const NodeFormData = (await new Response(new URLSearchParams('a=1')).formData()).constructor as typeof FormData
  vi.stubGlobal('FormData', NodeFormData)
}
