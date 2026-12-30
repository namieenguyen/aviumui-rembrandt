import artifact from '@actions/artifact'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { transfer } from './transfer.mjs'

const env = process.env
const root = join(env.RUNNER_TEMP, 'android')
const name = env.INPUT_CHECKPOINT
let run = env.GITHUB_RUN_ID
let sha = env.GITHUB_SHA
let client = artifact

// Only the first phase can import the pre-staging workflow's output. All
// subsequent transfers use the current run's scoped artifact client.
if (env.INPUT_MODE === 'restore' && /^k60e-session-[1-3]-[0-9]+$/.test(name)) {
  const prior = JSON.parse(readFileSync(join(env.GITHUB_WORKSPACE, 'ci/predecessor.json')))
  if (!env.IMPORT_TOKEN || prior.repository !== env.GITHUB_REPOSITORY) {
    throw Error('Unexpected prior workflow')
  }
  run = prior.id
  sha = prior.sha
  const [repositoryOwner, repositoryName] = prior.repository.split('/')
  const findBy = { repositoryOwner, repositoryName, workflowRunId: run, token: env.IMPORT_TOKEN }
  client = {
    getArtifact: key => artifact.getArtifact(key, { findBy }),
    downloadArtifact: (id, options) => artifact.downloadArtifact(id, { ...options, findBy })
  }
  delete env.IMPORT_TOKEN
}
const identity = [env.GITHUB_REPOSITORY, run, sha, root].join('/')
await transfer(client, env.INPUT_MODE, name, root, env.RUNNER_TEMP, identity,
               env.CHECKPOINT_TEST === 'true' ? 1024 * 1024 : undefined)
