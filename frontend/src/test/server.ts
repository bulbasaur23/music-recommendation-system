import { setupServer } from 'msw/node'
import { handlers } from './handlers'

// One mock API for every test; a test adds its own answers with server.use(...)
export const server = setupServer(...handlers)
