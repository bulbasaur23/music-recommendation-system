import { render, screen, within } from '@testing-library/react'
import { profileOut } from '@/test/fixtures'
import { FactsTable } from './FactsTable'
import { PitchChart } from './PitchChart'
import { RadarChart } from './RadarChart'

const names = { youName: 'Mr. Blue Sky', matchName: 'Golden Slumbers' }

test('radar: an svg with six labelled axes and two shapes, values in a table', () => {
  render(<RadarChart you={profileOut()} match={profileOut({ tempo: 124 })} {...names} />)
  expect(screen.getByRole('img', { name: 'Mr. Blue Sky and Golden Slumbers on six measured traits' })).toBeInTheDocument()
  expect(screen.getByText('118 vs 124 BPM')).toBeInTheDocument()
  expect(screen.getByText('0.71 vs 0.71')).toBeInTheDocument() // unitless trait
  expect(document.querySelectorAll('svg polygon.shape')).toHaveLength(2)
  const table = screen.getByRole('table', { name: 'Measured traits' })
  expect(within(table).getAllByRole('row')).toHaveLength(7) // header + six traits
  expect(within(table).getByText('118 BPM (above 61%)')).toBeInTheDocument()
})

test('radar without percentiles says so', () => {
  render(<RadarChart you={profileOut({ percentile: null })} match={profileOut()} {...names} />)
  expect(screen.getByText('Not enough catalog songs to compare.')).toBeInTheDocument()
  expect(document.querySelectorAll('svg polygon.shape')).toHaveLength(0)
})

test('pitch profile: twelve notes for both songs, and each key', () => {
  render(<PitchChart you={profileOut()} match={profileOut({ key: 'D minor' })} {...names} />)
  expect(screen.getByRole('img', { name: 'Pitch profile of Mr. Blue Sky and Golden Slumbers, C to B' })).toBeInTheDocument()
  expect(document.querySelectorAll('svg rect.bar')).toHaveLength(24)
  for (const note of ['C', 'C♯', 'D', 'B']) expect(screen.getByText(note)).toBeInTheDocument()
  expect(screen.getByText('Mr. Blue Sky: G major')).toBeInTheDocument()
  expect(screen.getByText('Golden Slumbers: D minor')).toBeInTheDocument()
})

test('pitch profile: a song without one is named, the other is still drawn', () => {
  render(<PitchChart you={profileOut({ chroma: [] })} match={profileOut()} {...names} />)
  expect(document.querySelectorAll('svg rect.bar')).toHaveLength(12)
  expect(screen.getByText('No pitch profile for Mr. Blue Sky.')).toBeInTheDocument()
})

test('facts show a dash for missing values', () => {
  render(<FactsTable you={profileOut({ key: null, genres: [], seconds: null })} match={profileOut()} {...names} />)
  const table = screen.getByRole('table', { name: 'Facts' })
  const key = within(table).getByRole('row', { name: /Key/ })
  expect(within(key).getAllByRole('cell').map((c) => c.textContent)).toEqual(['—', 'G major'])
  const genres = within(table).getByRole('row', { name: /Genres/ })
  expect(within(genres).getAllByRole('cell').map((c) => c.textContent)).toEqual(['—', 'Pop 61%, Rock 22%, Dance 7%'])
  expect(within(table).getByRole('row', { name: /Seconds analysed/ })).toHaveTextContent('—30 s')
})
