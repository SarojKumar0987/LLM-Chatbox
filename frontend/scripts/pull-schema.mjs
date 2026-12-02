import { execFileSync } from 'node:child_process'
import { existsSync, writeFileSync } from 'node:fs'
import path from 'node:path'

const backend = path.resolve(import.meta.dirname, '..', '..', 'backend')
const python = [
  path.join(backend, 'venv', 'Scripts', 'python.exe'),
  path.join(backend, 'venv', 'bin', 'python'),
].find((p) => existsSync(p))
if (!python) {
  console.error('Backend virtualenv not found in', backend)
  process.exit(1)
}
const sdl = execFileSync(
  python,
  ['-c', 'from app.graphql.schema import schema; print(schema.as_str())'],
  { cwd: backend, encoding: 'utf8', maxBuffer: 16 * 1024 * 1024 },
)
writeFileSync(path.join(import.meta.dirname, '..', 'schema.graphql'), sdl)
console.warn('schema.graphql updated')
