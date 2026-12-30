import artifact from '@actions/artifact'
import { join } from 'node:path'
import { transfer } from './transfer.mjs'

const env = process.env
const root = join(env.RUNNER_TEMP, 'android')
const identity = [env.GITHUB_REPOSITORY, env.GITHUB_RUN_ID, env.GITHUB_SHA, root].join('/')
await transfer(artifact, env.INPUT_MODE, env.INPUT_CHECKPOINT, root, env.RUNNER_TEMP, identity,
               env.CHECKPOINT_TEST === 'true' ? 1024 * 1024 : undefined)
