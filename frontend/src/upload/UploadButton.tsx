import { type KeyboardEvent, useEffect, useId, useRef, useState } from 'react'
import { ACCEPT_ALL, checkFile, FORMATS, UPLOAD_MAX_MB } from './formats'

const NOTE = `All up to ${UPLOAD_MAX_MB} MB. A WAV longer than about 2 minutes is over the limit.`

/** Upload as a split button: the main part opens the file picker for every format; the
 *  arrow opens a menu (WAI-ARIA menu button) of the formats, and picking one opens the
 *  picker filtered to it. Files that can't be sent are refused here, before any upload. */
export function UploadButton({ onFile, onRefused, busy }: { onFile(file: File): void; onRefused(message: string): void; busy: boolean }) {
  const input = useRef<HTMLInputElement>(null)
  const arrow = useRef<HTMLButtonElement>(null)
  const wrap = useRef<HTMLDivElement>(null)
  const items = useRef<(HTMLButtonElement | null)[]>([])
  const [open, setOpen] = useState(false)
  const menuId = useId()
  const noteId = useId()

  function openPicker(accept: string) {
    if (!input.current) return
    input.current.accept = accept
    input.current.click()
  }

  function close(refocus: boolean) {
    setOpen(false)
    if (refocus) arrow.current?.focus()
  }

  function pick(accept: string) {
    close(true)
    openPicker(accept)
  }

  // The first format has focus when the menu opens
  useEffect(() => {
    if (open) items.current[0]?.focus()
  }, [open])

  // A press anywhere outside closes the menu
  useEffect(() => {
    if (!open) return
    const onDown = (e: PointerEvent) => {
      if (!wrap.current?.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('pointerdown', onDown)
    return () => document.removeEventListener('pointerdown', onDown)
  }, [open])

  function onMenuKey(e: KeyboardEvent<HTMLButtonElement>, i: number) {
    const n = FORMATS.length
    const go = (j: number) => items.current[(j + n) % n]?.focus()
    if (e.key === 'ArrowDown') go(i + 1)
    else if (e.key === 'ArrowUp') go(i - 1)
    else if (e.key === 'Home') go(0)
    else if (e.key === 'End') go(n - 1)
    else if (e.key === 'Escape') close(true)
    else if (e.key === 'Tab') close(false)
    else return
    if (e.key !== 'Tab') e.preventDefault()
  }

  return (
    <div className="seek-upload" ref={wrap}>
      <button
        type="button"
        className="seek-upload-main"
        data-cursor="UPLOAD"
        aria-label={busy ? 'Analysing…' : 'Upload a song'} // starts with the visible word
        disabled={busy}
        onClick={() => openPicker(ACCEPT_ALL)}
      >
        {busy ? 'Analysing…' : 'Upload'}
      </button>
      <button
        type="button"
        ref={arrow}
        className="seek-upload-arrow"
        aria-label="Choose a format"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        disabled={busy}
        onClick={() => setOpen((o) => !o)}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            e.preventDefault()
            setOpen(true)
          }
        }}
      >
        <span aria-hidden="true">▾</span>
      </button>
      {open && (
        <div className="seek-upload-popup">
          <ul className="seek-upload-menu" id={menuId} role="menu" aria-label="Upload formats" aria-describedby={noteId}>
            {FORMATS.map((f, i) => (
              <li key={f.id} role="none">
                <button
                  type="button"
                  role="menuitem"
                  tabIndex={-1}
                  ref={(el) => {
                    items.current[i] = el
                  }}
                  onClick={() => pick(f.accept)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault()
                      pick(f.accept)
                    } else onMenuKey(e, i)
                  }}
                >
                  {f.label}
                </button>
              </li>
            ))}
          </ul>
          <p className="seek-upload-note" id={noteId}>
            {NOTE}
          </p>
        </div>
      )}
      <input
        ref={input}
        type="file"
        hidden
        aria-label="Song file"
        accept={ACCEPT_ALL}
        onChange={(e) => {
          const file = e.target.files?.[0]
          e.target.value = '' // the same file can be chosen again
          if (!file) return
          const refused = checkFile(file)
          if (refused) onRefused(refused)
          else onFile(file)
        }}
      />
    </div>
  )
}
