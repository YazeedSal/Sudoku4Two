// Generates rest.ts and live.ts from the exported schemas. Run through `make contract`.
// usage: node generate.mjs SCHEMA_DIR OUT_DIR
import { readFile, writeFile } from 'node:fs/promises'
import { join, resolve } from 'node:path'
import { compile } from 'json-schema-to-typescript'

const [schemaDir, outDir] = process.argv.slice(2).map((dir) => resolve(dir))

const header = (source) => `/* eslint-disable */
// GENERATED FILE - DO NOT EDIT.
// Source: api/app/contract/ (via contract/${source}). Regenerate with \`make contract\`.`

const read = async (name) => JSON.parse(await readFile(join(schemaDir, name), 'utf8'))

async function generate(schema, source, target) {
  const code = await compile(schema, schema.title, {
    additionalProperties: false,
    bannerComment: header(source),
    ignoreMinAndMaxItems: true,
    unreachableDefinitions: true,
  })
  await writeFile(join(outDir, target), code)
}

const object = (properties, required = Object.keys(properties)) => ({
  type: 'object',
  properties,
  required,
  additionalProperties: false,
})

// One entry per operation: what to send and what comes back on success.
function endpoints(paths) {
  const result = {}
  for (const [path, operations] of Object.entries(paths)) {
    for (const [method, operation] of Object.entries(operations)) {
      const params = (location) => {
        const list = (operation.parameters ?? []).filter((p) => p.in === location)
        if (list.length === 0) return { type: 'null' }
        return object(
          Object.fromEntries(list.map((p) => [p.name, p.schema])),
          list.filter((p) => p.required).map((p) => p.name),
        )
      }
      const success = Object.keys(operation.responses).find((status) => status.startsWith('2'))
      result[operation.operationId] = object({
        method: { const: method.toUpperCase() },
        path: { const: path },
        params: params('path'),
        query: params('query'),
        body: operation.requestBody?.content['application/json'].schema ?? { type: 'null' },
        response: operation.responses[success].content['application/json'].schema,
      })
    }
  }
  return result
}

const openapi = await read('openapi.json')
const rest = {
  title: 'Endpoints',
  description: 'The REST endpoints by operation id.',
  ...object(endpoints(openapi.paths)),
  $defs: openapi.components.schemas,
}
await generate(
  JSON.parse(JSON.stringify(rest).replaceAll('#/components/schemas/', '#/$defs/')),
  'openapi.json',
  'rest.ts',
)
await generate(await read('live.schema.json'), 'live.schema.json', 'live.ts')
