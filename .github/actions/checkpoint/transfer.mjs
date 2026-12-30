import { createHash } from 'node:crypto'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { createReadStream, openSync, closeSync, writeSync, existsSync, mkdtempSync,
         readFileSync, writeFileSync, rmSync, unlinkSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
const helper = fileURLToPath(new URL('../../../ci/merge.py', import.meta.url))
import { pipeline } from 'node:stream/promises'

// Keep only one compressed block on disk alongside the build, including on restore.
export async function transfer(client, mode, name, root, temp, identity, blockSize = 1024 ** 3) {
  if (!/^k60e-[a-z0-9-]+$/.test(name)) throw Error('Invalid checkpoint name')
  const scratch = mkdtempSync(join(temp, 'checkpoint-'))
  const part = join(scratch, 'block')
  const manifest = join(scratch, 'index.json')
  const upload = async (suffix, file) => {
    const { id } = await client.uploadArtifact(name + suffix, [file], scratch,
                                              { retentionDays: 1, compressionLevel: 0 })
    if (!id) throw Error('Artifact was not finalized')
    return id
  }
  const download = id => client.downloadArtifact(id, { path: scratch })
  const checkOutput = () => {
    if (!existsSync(join(root, 'out/.ninja_log'))) throw Error('Missing Ninja state')
  }

  async function save(stream) {
    const blocks = []
    let fd, hash, size = 0
    try {
      for await (const buf of stream) {
        let start = 0
        while (start < buf.length) {
          if (!size) {
            fd = openSync(part, 'wx')
            hash = createHash('sha256')
          }
          const bytes = writeSync(fd, buf, start, Math.min(blockSize - size, buf.length - start))
          if (bytes === 0) throw Error('Short write')
          hash.update(buf.subarray(start, start + bytes))
          size += bytes
          start += bytes
          if (size === blockSize) await flush()
        }
      }
      if (size) await flush()
      return blocks
    } finally {
      if (fd !== undefined) closeSync(fd)
    }
    async function flush() {
      closeSync(fd)
      fd = undefined
      const id = await upload('-' + blocks.length, part)
      blocks.push({ id, size, sha256: hash.digest('hex') })
      unlinkSync(part)
      size = 0
    }
  }

  async function* restore(blocks) {
    for (const { id, sha256, size } of blocks) {
      await download(id)
      const hash = createHash('sha256')
      let count = 0
      for await (const buf of createReadStream(part)) {
        count += buf.length
        hash.update(buf)
      }
      if (count !== size || hash.digest('hex') !== sha256) throw Error('Corrupt checkpoint block')
      yield* createReadStream(part)
      unlinkSync(part)
    }
  }

  let tar
  try {
    const partial = mode === 'pack' || mode === 'merge'
    if (mode === 'save' || mode === 'pack') {
      checkOutput()
      tar = partial ? spawn('python3', [helper, 'pack'], { cwd: root, stdio: ['ignore', 'pipe', 'inherit'] })
                    : spawn('tar', ['--format=posix', '--pax-option=delete=atime,delete=ctime',
        '-I', 'zstd -T2 -3', '-cf', '-', 'out'], { cwd: root, stdio: ['ignore', 'pipe', 'inherit'] })
      const [blocks, [code]] = await Promise.all([save(tar.stdout), once(tar, 'close')])
      if (code !== 0 || !blocks.length) throw Error('Could not archive build output')
      // Only publish an index after every block and tar itself succeeded.
      writeFileSync(manifest, JSON.stringify({ identity, blocks, partial }))
      await upload('-index', manifest)
      console.log('Saved', blocks.length, 'blocks for', name)
    } else if (mode === 'restore' || mode === 'merge') {
      if (partial) checkOutput()
      else if (existsSync(join(root, 'out'))) throw Error('Refusing to overwrite an existing build')
      const { artifact } = await client.getArtifact(name + '-index')
      await download(artifact.id)
      const data = JSON.parse(readFileSync(manifest, 'utf8'))
      if (data.identity !== identity || data.partial !== partial || !data.blocks.length) throw Error('Checkpoint mismatch')
      tar = partial ? spawn('python3', [helper, 'merge'], { cwd: root, stdio: ['pipe', 'inherit', 'inherit'] })
                    : spawn('tar', ['--zstd', '--no-same-owner', '-xf', '-'],
                  { cwd: root, stdio: ['pipe', 'inherit', 'inherit'] })
      const [, [code]] = await Promise.all([pipeline(restore(data.blocks), tar.stdin), once(tar, 'close')])
      if (code !== 0) throw Error('Checkpoint extraction failed')
      checkOutput()
      console.log('Restored', data.blocks.length, 'verified blocks from', name)
    } else throw Error('Unknown mode')
  } finally {
    if (tar && tar.exitCode === null) tar.kill()
    rmSync(scratch, { recursive: true, force: true })
  }
}
