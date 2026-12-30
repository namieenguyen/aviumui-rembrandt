import artifact from '@actions/artifact'
import { join } from 'node:path'
import { transfer } from './transfer.mjs'

const env = process.env
const root = join(env.RUNNER_TEMP, 'android')
const identity = [env.GITHUB_REPOSITORY, env.GITHUB_RUN_ID, env.GITHUB_SHA, root].join('/')
const names = env.INPUT_CHECKPOINT.trim().split(/\s+/)
const count = env.INPUT_MODE === 'merge' ? 3 : 1
if (names.length !== count || new Set(names).size !== count) throw Error('Missing or duplicate checkpoint')
for (const name of names) {
  await transfer(artifact, env.INPUT_MODE, name, root, env.RUNNER_TEMP, identity,
                 env.CHECKPOINT_TEST === 'true' ? 1024 * 1024 : undefined)
}
