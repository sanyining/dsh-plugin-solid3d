// solid3d — watertight solid modelling for DeepSeek Harness.
// Registers one model-facing tool that drives the bundled kit.py builder.
import { spawn } from 'node:child_process'
import { existsSync, readdirSync, statSync } from 'node:fs'
import { homedir } from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

export const name = 'solid3d'
export const inject = ['tools']

const HERE = path.dirname(fileURLToPath(import.meta.url))
const KIT = path.join(HERE, 'kit.py')

function runtimeCandidates() {
  const out = []
  if (process.env.DSH_PYTHON) out.push(process.env.DSH_PYTHON)
  try {
    const base = path.join(homedir(), '.dsh', 'dsh-runtimes')
    for (const entry of readdirSync(base)) {
      const p = path.join(base, entry, 'dependencies', 'python', 'bin', 'python3')
      if (existsSync(p)) out.push(p)
    }
  } catch { /* optional */ }
  return [...out, '/opt/homebrew/bin/python3', '/usr/local/bin/python3', 'python3']
}

let cachedPython

function run(cmd, args, options = {}) {
  return new Promise((resolve) => {
    const child = spawn(cmd, args, { ...options, stdio: ['ignore', 'pipe', 'pipe'] })
    let stdout = ''
    let stderr = ''
    child.stdout.on('data', (d) => { stdout += d })
    child.stderr.on('data', (d) => { stderr += d })
    const onAbort = () => { try { child.kill('SIGKILL') } catch { /* already gone */ } }
    options.signal?.addEventListener('abort', onAbort, { once: true })
    child.on('error', (err) => { options.signal?.removeEventListener('abort', onAbort); resolve({ code: -1, stdout, stderr: String(err?.message ?? err) }) })
    child.on('close', (code) => { options.signal?.removeEventListener('abort', onAbort); resolve({ code: code ?? -1, stdout, stderr }) })
  })
}

async function pickPython(signal) {
  if (cachedPython) return cachedPython
  for (const candidate of runtimeCandidates()) {
    const probe = await run(candidate, ['-c', 'import numpy, PIL'], { signal })
    if (probe.code === 0) { cachedPython = candidate; return candidate }
  }
  return undefined
}

function clip(text, limit = 6000) {
  if (text.length <= limit) return text
  return `${text.slice(0, limit)}\n… (${text.length - limit} more characters truncated)`
}

const TOOL = {
  name: 'solid3d',
  description:
    'Build or inspect a watertight solid 3D model locally. Builds closed-manifold meshes with real thickness, optional relief displacement taken from a reference image, then writes OBJ + MTL + STL + GLB (vertex colours) and four preview renders. Use it when the result must be a solid object rather than a single-sided textured shell.',
  parameters: {
    type: 'object',
    properties: {
      action: {
        type: 'string',
        enum: ['build', 'check', 'render'],
        description: 'build creates a model; check reports manifold status, volume and bounds of an existing OBJ; render writes four preview PNGs beside an existing OBJ.',
      },
      preset: {
        type: 'string',
        enum: ['stele', 'slab', 'rock'],
        description: 'Shape family for build. stele is a standing tablet with a base, slab a thin relief panel, rock a noise-displaced boulder.',
      },
      out: {
        type: 'string',
        description: 'Output directory for build; absolute, or relative to the host process directory. Defaults to ./solid3d/<preset>.',
      },
      path: {
        type: 'string',
        description: 'Existing OBJ file path for check or render.',
      },
      height: { type: 'number', description: 'Height in metres (build). Default 2.6 for stele, 2.0 for slab.' },
      width: { type: 'number', description: 'Width in metres (build). Default 1.3 for stele, 3.0 for slab.' },
      thickness: { type: 'number', description: 'Depth in metres (build). Default 0.42 for stele, 0.15 for slab.' },
      carve: { type: 'number', description: 'Relief amplitude in metres, peak-to-centre (build). Default 0.035 for stele, 0.03 for slab.' },
      image: { type: 'string', description: 'Reference image whose luminance becomes relief displacement. Use flat-lit artwork or a rubbing, not a lit render.' },
      region: { type: 'string', description: 'Pixel crop of that image as x0,x1,y0,y1. Default 1000,1330,80,720.' },
      seed: { type: 'number', description: 'Noise seed for rock and edge irregularity.' },
      noRender: { type: 'boolean', description: 'Skip the four preview renders to save time.' },
    },
    required: ['action'],
  },
  output: {
    schema: { type: 'string' },
    render: (_args, value) => [{ type: 'text', text: value }],
  },
  async execute(args, exec) {
    const python = await pickPython(exec.signal)
    if (!python) {
      throw new Error('no Python runtime with numpy and Pillow was found; set DSH_PYTHON to an interpreter that has both')
    }

    const argv = [KIT]
    if (args.action === 'check' || args.action === 'render') {
      if (!args.path) throw new Error(`${args.action} requires path`)
      argv.push(args.action, args.path)
      if (args.action === 'render') argv.push('--prefix', 'preview')
    } else {
      argv.push(args.preset ?? 'stele')
      if (args.out) argv.push('--out', args.out)
      if (args.height !== undefined) argv.push('--height', String(args.height))
      if (args.width !== undefined) argv.push('--width', String(args.width))
      if (args.thickness !== undefined) argv.push('--thickness', String(args.thickness))
      if (args.carve !== undefined) argv.push('--carve', String(args.carve))
      if (args.seed !== undefined) argv.push('--seed', String(args.seed))
      if (args.image) argv.push('--image', args.image)
      if (args.region) argv.push('--region', args.region)
      if (args.noRender) argv.push('--render', '0')
    }

    const result = await run(python, argv, { signal: exec.signal })
    const body = [result.stdout.trim(), result.stderr.trim()].filter(Boolean).join('\n')
    if (result.code !== 0) {
      throw new Error(`kit.py exited with code ${result.code}\n${clip(body)}`)
    }

    const lines = [clip(body)]
    if (args.action === 'build') {
      const dir = path.resolve(args.out ?? path.join(process.cwd(), 'solid3d', args.preset ?? 'stele'))
      const produced = ['model.obj', 'model.mtl', 'model.stl', 'model.glb']
        .map((f) => path.join(dir, f))
        .filter((p) => { try { return statSync(p).isFile() } catch { return false } })
      if (args.noRender !== true) {
        for (const f of readdirSync(dir)) if (f.endsWith('.png')) produced.push(path.join(dir, f))
      }
      lines.push('', 'files:', ...produced.map((p) => `  ${p}`))
    }
    return lines.join('\n')
  },
}

export function apply(ctx) {
  ctx.effect(() => ctx.tools.register(TOOL))
}
