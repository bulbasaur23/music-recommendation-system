import { screen } from '@testing-library/react'
import App from '@/App'
import { renderWithProviders } from '@/test/render'

test('the landing route renders the headline', () => {
  renderWithProviders(<App />, { route: '/' })
  expect(
    screen.getByRole('heading', { level: 1, name: 'Every song has a place on the map.' }),
  ).toBeInTheDocument()
})
