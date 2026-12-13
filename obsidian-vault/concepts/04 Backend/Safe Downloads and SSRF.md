---
tags: [concept, track/backend]
track: backend
task: 3
status: written
---
# Safe Downloads and SSRF

> Track 4: Backend / Security · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 3 (`ItunesClient.download_preview`)
> 📒 Learned in: [[Task 03 - iTunes client]]

## 1. Temp files that can't leak
Project rule: **never keep audio**. The download is a *context manager*:
```python
@contextmanager
def download_preview(url):
    path = mkstemp(...)
    try:
        stream_into(path)
        yield path            # caller analyses the file here
    finally:
        path.unlink(missing_ok=True)   # runs on success, exception or early return
```
`finally` is the only reliable place for cleanup. Tested: raising inside the `with` block still deletes the file, and the temp dir has no `musicrec-*.m4a` left after the whole suite (we checked: 0).

## 2. Resource limits
- **Content-Length check** before downloading (reject a declared size above 10 MB).
- **Running byte count** while streaming: a server can lie or omit the header.
- Empty body = error (nothing to analyse).
A cap protects disk and memory from broken or malicious URLs.

## 3. SSRF (server-side request forgery)
If our server fetches URLs that come from data (an API response, a DB row, a user), an attacker who controls that data can make **our server** request things *they* can't reach:
- `http://169.254.169.254/latest/meta-data/`: cloud metadata endpoints hand out credentials
- `http://localhost:5432`, internal admin panels, other containers
- `file:///etc/passwd`

### Defence: an allowlist (not a blocklist)
```python
https only AND hostname ends with ".apple.com" or ".mzstatic.com"
```
- An **allowlist** names what's permitted, so everything else is denied. A blocklist always misses something (IPv6, decimal IPs, DNS tricks).
- Check the **parsed hostname**, never `"apple.com" in url`. Tested trick: `https://apple.com.evil.com/` is rejected because the hostname ends with `evil.com`.

## Exercise
Why would `if "apple.com" in url` be broken? Find three URLs that pass that check but aren't Apple's.

## Connects to
- [[HTTP and REST]]
- [[Background Jobs and Schedulers]]
- [[Audio Windowing and Aggregation]]
- [[Testing with Mocks]]
