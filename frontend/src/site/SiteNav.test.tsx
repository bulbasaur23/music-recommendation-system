import { screen, within } from '@testing-library/react'
import App from '@/App'
import { renderWithProviders } from '@/test/render'

test('the navbar links to every page', () => {
  renderWithProviders(<App />, { route: '/' })
  const nav = screen.getByRole('navigation', { name: 'Main' })
  const link = (name: string) => within(nav).getByRole('link', { name })
  expect(link('Segue')).toHaveAttribute('href', '/')
  expect(link('Home')).toHaveAttribute('href', '/')
  expect(link('Search / Upload')).toHaveAttribute('href', '/search')
  expect(link('How it works')).toHaveAttribute('href', '/#features')
  expect(link('Analysis')).toHaveAttribute('href', '/#analysis')
  expect(link('Settings')).toHaveAttribute('href', '/settings')
  expect(within(nav).getByRole('group', { name: 'Main colour' })).toBeInTheDocument()
})

test('the current page is marked', () => {
  renderWithProviders(<App />, { route: '/search' })
  const nav = screen.getByRole('navigation', { name: 'Main' })
  expect(within(nav).getByRole('link', { name: 'Search / Upload' })).toHaveAttribute('aria-current', 'page')
  expect(within(nav).getByRole('link', { name: 'Home' })).not.toHaveAttribute('aria-current')
})
