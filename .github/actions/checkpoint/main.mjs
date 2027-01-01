import artifact from '@actions/artifact'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { transfer } from './transfer.mjs'

const env = process.env
const root = join(env.RUNNER_TEMP, 'android')
const names = env.INPUT_CHECKPOINT.trim().split(/\s+/)
const count = env.INPUT_MODE === 'merge' ? 3 : 1
if (names.length !== count || new Set(names).size !== count) throw Error('Missing or duplicate checkpoint')
const token = env.IMPORT_TOKEN
delete env.IMPORT_TOKEN
for (let name of names) {
  let run = env.GITHUB_RUN_ID
  let sha = env.GITHUB_SHA
  let client = artifact
  if (name.startsWith('prior-')) {
    const old = JSON.parse(readFileSync(join(env.GITHUB_WORKSPACE, 'ci/recovery.json')))
    name = name.slice('prior-'.length)
    const sources = old.sources.filter(s => Object.hasOwn(s.checkpoints, name))
    if (sources.length !== 1 || !token || old.repo !== env.GITHUB_REPOSITORY ||
        sources[0].checkpoints[name] !== env.INPUT_MODE) throw Error('Unexpected recovery input')
    run = sources[0].id
    sha = sources[0].sha
    const [repositoryOwner, repositoryName] = old.repo.split('/')
    const findBy = { repositoryOwner, repositoryName, workflowRunId: run, token }
    client = {
      getArtifact: key => artifact.getArtifact(key, { findBy }),
      downloadArtifact: (id, options) => artifact.downloadArtifact(id, { ...options, findBy })
    }
  }
  const identity = [env.GITHUB_REPOSITORY, run, sha, root].join('/')
  await transfer(client, env.INPUT_MODE, name, root, env.RUNNER_TEMP, identity,
                 env.CHECKPOINT_TEST === 'true' ? 1024 * 1024 : undefined)
}
