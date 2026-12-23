import { writeFile, mkdir } from 'node:fs/promises'
import { z } from 'zod'
import { EpisodeSchema, RequestSchema } from '../src/schema'
import { sample, sampleInput } from '../src/sample'
import { generateBlueprint, imageJob } from '../src/blueprint'
import { audit } from '../src/audit'
import { fix } from '../src/edit'
await mkdir('examples', { recursive: true })
const save = async (name: string, data: unknown) =>
  writeFile('examples/' + name + '.json', JSON.stringify(data, null, 2) + '\n')
await save('scene', sampleInput)
await save('episode', sample)
await save('episode.schema', z.toJSONSchema(EpisodeSchema))
await save('request.schema', z.toJSONSchema(RequestSchema))
await save('draft', await generateBlueprint(sampleInput))
await save('audit', audit(sample))
await save('prompt-P004', imageJob(sample, sample.panels[3]))
let corrected = sample
for (const code of ['FONT', 'OCCLUSION', 'HOLD']) {
  const f = audit(corrected).findings.find((f) => f.code === code)!
  corrected = fix(corrected, f, true)
}
await save('corrected', corrected)
await save('audit-corrected', audit(corrected))
console.log('Skor', audit(sample).score, '→', audit(corrected).score)

await save('prompt-P004-corrected', imageJob(corrected, corrected.panels[3]))
