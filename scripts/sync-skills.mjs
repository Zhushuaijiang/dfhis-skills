#!/usr/bin/env node
/**
 * DFHIS Skills SSOT Governance & Sync Script
 *
 * Single Source of Truth: ~/workspace/code/dongfang/dfhis-skills/skills/
 * Responsibilities:
 *  1. Audit all skills (frontmatter, broken relative links, junk files, selftests)
 *  2. Regenerate SKILL_INDEX.md & skill-index.json in dfhis-skills and ~/.agents/skills
 *  3. Sync the 22 core global base skills to ~/.agents/skills (optional --sync-claude / --sync-codex)
 *  4. Validate all configured workspace .agents/skills.json manifests
 */

import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs'
import { cp, mkdir, rm, writeFile } from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'
import { spawnSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)
const REPO_ROOT = path.resolve(__dirname, '..')
const SKILLS_DIR = path.join(REPO_ROOT, 'skills')
const HOME = os.homedir()

const GLOBAL_BASE_SKILLS = [
  'agent-credential-safety',
  'devextreme-diagnostics',
  'dfhis-company-environment',
  'dfhis-data-change-sql',
  'dfhis-e2e-reuse',
  'dfhis-reopen-lessons',
  'dfhis-shared-api-contract',
  'dfhis-ui-test-delivery',
  'dingtalk-group-notify',
  'gitlab-network-delivery',
  'his-deliver',
  'his-mcp-knowledge',
  'his-release-merge',
  'his-workflow-harness',
  'requirement-contract-gate',
  'requirement-delivery-flow',
  'requirement-quality-audit',
  'skill-memory',
  'ui-spec-review',
  'vision',
  'yunxiao-contacts',
  'yunxiao-requirement-archiver'
]

const L0_SET = new Set([
  'yunxiao-requirement-archiver',
  'his-workflow-harness',
  'his-deliver',
  'requirement-delivery-flow',
  'requirement-contract-gate',
  'his-evidence-prompt-guide',
  'multi-agent-wave-dispatch'
])

const L1_SET = new Set([
  ...GLOBAL_BASE_SKILLS,
  'df-testcase-template',
  'dfhis-defect-triage-daily',
  'dfhis-laya-triage',
  'dfhis-frontend-unit-test-guide',
  'dfhis-java-unit-test-guide',
  'his-workspace-batch-pull',
  'his-repo-change-inventory',
  'his-agent-platform-architecture',
  'his-agent-platform-turns',
  'codebase-reverse',
  'cors-browser',
  'dfhis-session-lookup',
  'dfhis-agg-requirement-merge',
  'his-frontend-plugin',
  'orca-secret-token-filling',
  'todesk-remote-terminal'
])

const WORKSPACE_CONFIGS = [
  path.join(HOME, 'workspace/code/dongfang/his/backend/.agents/skills.json'),
  path.join(HOME, 'workspace/code/dongfang/his/web/.agents/skills.json'),
  path.join(HOME, 'workspace/code/dongfang/his/qc-ai/.agents/skills.json'),
  path.join(HOME, 'workspace/code/dongfang/ygt/.agents/skills.json'),
  path.join(HOME, 'workspace/yunxiao/.agents/skills.json'),
  path.join(HOME, 'workspace/code/dongfang/his-release-merge/.agents/skills.json')
]

function walkFiles(dir, base = dir) {
  const results = []
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name)
    const rel = path.relative(base, full)
    if (entry.isDirectory()) {
      results.push(...walkFiles(full, base))
    } else {
      results.push({ full, rel })
    }
  }
  return results
}

function auditSkillsDir(skillsDir) {
  const dirs = readdirSync(skillsDir, { withFileTypes: true })
    .filter((d) => d.isDirectory() && !d.name.startsWith('.'))
    .map((d) => d.name)
    .sort()

  const errors = []
  const linkRx = /\[[^\]]+\]\(([^)]+)\)/g
  const forbiddenPathRx = /\/Users\/(?:jianzhu|jijiguowangdemac|ygd)|C:[\\/]+Users[\\/]+13406|D:[\\/]+(?:MacRestore|cursor_wrok|workspace[\\/]+local-secrets)|\/Volumes\/扩展盘|id:3cac58b3-[0-9a-f-]+|v18\.20\.8/
  const skillMeta = []
  const texts = {}
  let totalFiles = 0

  for (const name of dirs) {
    const sdir = path.join(skillsDir, name)
    const smPath = path.join(sdir, 'SKILL.md')
    if (!existsSync(smPath)) {
      errors.push(`Missing SKILL.md: ${name}`)
      continue
    }
    const files = walkFiles(sdir)
    totalFiles += files.length
    for (const f of files) {
      const parts = f.rel.split(path.sep)
      if (
        parts.some((p) => p.startsWith('.') || p === '__pycache__') ||
        f.rel.endsWith('.pyc') ||
        f.rel.endsWith('.cred') ||
        f.rel.endsWith('.credential')
      ) {
        errors.push(`Forbidden artifact in skill ${name}: ${f.rel}`)
      }
      if (/\.(png|jpg|jpeg|gif|mp4|webm)$/i.test(f.rel)) {
        errors.push(`Archived media/screenshot in skill ${name}: ${f.rel}`)
      }
      if (/\.(md|js|cjs|mjs|py|sh|ps1|json|ya?ml|txt)$/i.test(f.rel)) {
        const content = readFileSync(f.full, 'utf8')
        if (forbiddenPathRx.test(content)) {
          errors.push(`Hardcoded host path in skill ${name}: ${f.rel}`)
        }
      }
    }

    const txt = readFileSync(smPath, 'utf8')
    texts[name] = txt
    if (!txt.startsWith('---')) {
      errors.push(`Missing YAML frontmatter: ${name}`)
    } else {
      const end = txt.indexOf('\n---', 3)
      if (end === -1) {
        errors.push(`Unclosed YAML frontmatter: ${name}`)
      } else {
        const fm = txt.slice(3, end)
        const mName = fm.match(/^name:\s*(.+)$/m)
        const mDesc = fm.match(/^description:\s*([\s\S]+?)(?:\n[a-zA-Z_-]+:|$)/m)
        if (!mName || !mDesc) {
          errors.push(`Missing name/description in frontmatter: ${name}`)
        } else {
          const fmName = mName[1].trim().replace(/^['"]|['"]$/g, '')
          if (fmName !== name) {
            errors.push(`Frontmatter name mismatch in ${name}: got ${fmName}`)
          }
        }
      }
    }

    for (const match of txt.matchAll(linkRx)) {
      const target = match[1].trim()
      if (/^(https?:|mailto:|#|file:|conversation:)/i.test(target)) {
        continue
      }
      const cleanPath = target.split('#')[0].split('?')[0]
      if (!cleanPath) continue
      const resolved = path.resolve(sdir, cleanPath)
      if (!existsSync(resolved)) {
        errors.push(`Broken relative link in ${name}/SKILL.md -> ${target}`)
      }
    }

    const mDesc = txt.match(/^description:\s*([\s\S]+?)(?:\n[a-zA-Z_-]+:|\n---)/m)
    const desc = mDesc ? mDesc[1].replace(/^[>|]-?\s*/, '').replace(/\s+/g, ' ').trim() : ''
    const lines = txt.split(/\r?\n/).length
    let layer = 'L2-HIS'
    if (L0_SET.has(name)) layer = 'L0'
    else if (L1_SET.has(name)) layer = 'L1'
    else if (name.startsWith('qc-') || name === 'his-qc-rule-integration') layer = 'L2-QC'
    else if (name === 'ygt') layer = 'L2-YGT'

    skillMeta.push({ name, layer, lines, description: desc, refsOut: [], refsIn: 0 })
  }

  const byName = new Map(skillMeta.map((s) => [s.name, s]))
  for (const s of skillMeta) {
    const txt = texts[s.name] || ''
    for (const other of dirs) {
      if (other !== s.name && txt.includes(other)) {
        s.refsOut.push(other)
        byName.get(other).refsIn += 1
      }
    }
    s.refsOut.sort()
  }

  return { dirs, skillMeta, totalFiles, errors }
}

function runSelftest(scriptPath) {
  const res = spawnSync(process.execPath, [scriptPath, 'selftest', '--json'], {
    encoding: 'utf8'
  })
  if (res.status !== 0) {
    throw new Error(`Selftest failed (${scriptPath}): ${res.stderr || res.stdout}`)
  }
}

function runPythonSelftest(scriptPath, extraArgs = ['selftest', '--json']) {
  const res = spawnSync('python3', ['-I', scriptPath, ...extraArgs], {
    encoding: 'utf8'
  })
  if (res.status !== 0) {
    throw new Error(`Python selftest failed (${scriptPath}): ${res.stderr || res.stdout}`)
  }
}

function formatIndexMarkdown(title, subtitle, skillMeta, prefixPath = 'skills/') {
  const layerDefs = [
    ['L0', 'L0 云效需求与交付编排层', '归档 → 需求合同门禁 → 实现 → 验证 → 交付回写'],
    ['L1', 'L1 质量门禁、测试脚手架与环境基建层', '参数缓存一致性、单测/E2E 复测、UI 规范、SQL 门禁、发版合并、GitLab/钉钉/云效协作'],
    ['L2-HIS', 'L2-HIS 东昉 HIS 核心业务与缺陷领域层', '门诊/住院/医嘱/收费/药库/病案/医技/主数据/医保/打印/报表等业务口径与排障'],
    ['L2-QC', 'L2-QC 病案质控 AI（qc-ai / VTE）专题层', '规则引擎、VTE 评估与复核工作站、证据定位、授权与部署发布'],
    ['L2-YGT', 'L2-YGT 医共体平台专题层', 'df-ygt 仓库同步、布局规范、Harness 验证与发布']
  ]
  const md = [
    `# ${title}`,
    '',
    subtitle,
    '',
    '## 分层统计',
    '',
    '| 层级 | 数量 | 职责范围 |',
    '| --- | --- | --- |'
  ]
  for (const [code, label, desc] of layerDefs) {
    const cnt = skillMeta.filter((s) => s.layer === code).length
    if (cnt > 0) md.push(`| ${label} | ${cnt} | ${desc} |`)
  }
  md.push('')
  for (const [code, label] of layerDefs) {
    const items = skillMeta
      .filter((s) => s.layer === code)
      .sort((a, b) => b.refsIn - a.refsIn || a.name.localeCompare(b.name))
    if (items.length === 0) continue
    md.push(`## ${label}（${items.length}）`, '')
    for (const s of items) {
      const short = s.description.length > 110 ? `${s.description.slice(0, 110)}...` : s.description
      md.push(`- [\`${s.name}\`](${prefixPath}${s.name}/SKILL.md)（入引用 ${s.refsIn}｜${s.lines} 行）：${short}`)
    }
    md.push('')
  }
  return `${md.join('\n')}\n`
}

async function main() {
  const args = new Set(process.argv.slice(2))
  const checkOnly = args.has('--check-only')
  const indexOnly = args.has('--index-only')
  const strictWorkspaces = args.has('--strict-workspaces')
  const syncClaude = args.has('--sync-claude')
  const syncCodex = args.has('--sync-codex')

  const audit = auditSkillsDir(SKILLS_DIR)
  if (audit.errors.length > 0) {
    console.error('Audit failed with errors:\n - ' + audit.errors.join('\n - '))
    process.exitCode = 1
    return
  }

  // Run bundled selftests
  runSelftest(path.join(SKILLS_DIR, 'dfhis-company-environment/scripts/his-param-consistency.mjs'))
  runSelftest(path.join(SKILLS_DIR, 'his-workflow-harness/scripts/his-workflow.mjs'))
  runPythonSelftest(path.join(SKILLS_DIR, 'dfhis-data-change-sql/scripts/check_data_change.py'))
  runPythonSelftest(path.join(SKILLS_DIR, 'todesk-remote-terminal/scripts/todesk_exec.py'))
  runPythonSelftest(path.join(SKILLS_DIR, 'dfhis-seata-orphan-lock/scripts/render_seata_sql.py'))
  runPythonSelftest(path.join(SKILLS_DIR, 'dfhis-lis-report-writeback/scripts/verify_lis_templates.py'), ['--json'])

  // Validate workspace skills.json configs (cross-machine: skip absent workspaces unless --strict-workspaces)
  const workspaceStatus = []
  for (const cfgPath of WORKSPACE_CONFIGS) {
    if (!existsSync(cfgPath)) {
      workspaceStatus.push({ path: cfgPath, ok: !strictWorkspaces, reason: strictWorkspaces ? 'missing' : 'skipped' })
      continue
    }
    try {
      const parsed = JSON.parse(readFileSync(cfgPath, 'utf8'))
      const valid = Array.isArray(parsed.entries) && parsed.entries.length > 0
      workspaceStatus.push({ path: cfgPath, ok: valid, reason: valid ? 'ok' : 'empty entries' })
    } catch (err) {
      workspaceStatus.push({ path: cfgPath, ok: false, reason: err.message })
    }
  }
  const badWs = workspaceStatus.filter((w) => !w.ok)
  if (badWs.length > 0) {
    console.error('Workspace skills.json validation failed:', JSON.stringify(badWs, null, 2))
    process.exitCode = 1
    return
  }

  const nowStr = new Date().toISOString().slice(0, 16).replace('T', ' ') + ' UTC'

  if (!checkOnly) {
    // 1. Update dfhis-skills index files
    await writeFile(
      path.join(REPO_ROOT, 'skill-index.json'),
      `${JSON.stringify({ schemaVersion: 2, generatedAt: nowStr, totalSkills: audit.skillMeta.length, skills: audit.skillMeta }, null, 2)}\n`
    )
    await writeFile(
      path.join(REPO_ROOT, 'SKILL_INDEX.md'),
      formatIndexMarkdown(
        'DFHIS Skills 索引总览',
        `- 更新时间：${nowStr}\n- 技能总数：**${audit.skillMeta.length}**（共 ${audit.totalFiles} 个文件，0 断链，已通过 selftest）`,
        audit.skillMeta,
        'skills/'
      )
    )

    // 2. Sync the 22 global base skills to ~/.agents/skills (unless --index-only)
    if (!indexOnly) {
      const syncTargets = [path.join(HOME, '.agents/skills')]
      if (syncClaude) syncTargets.push(path.join(HOME, '.claude/skills'))
      if (syncCodex) syncTargets.push(path.join(HOME, '.codex/skills'))

      for (const targetRoot of syncTargets) {
        await mkdir(targetRoot, { recursive: true })
        for (const name of GLOBAL_BASE_SKILLS) {
          const src = path.join(SKILLS_DIR, name)
          const dst = path.join(targetRoot, name)
          if (!existsSync(src)) {
            throw new Error(`Core base skill missing in SSOT: ${name}`)
          }
          await rm(dst, { recursive: true, force: true })
          await cp(src, dst, { recursive: true })
        }
      }

      // 3. Refresh ~/.agents/skills/SKILL_INDEX.md & skill-index.json for global base
      const globalBaseMeta = audit.skillMeta.filter((s) => GLOBAL_BASE_SKILLS.includes(s.name))
      const globalRoot = path.join(HOME, '.agents/skills')
      await writeFile(
        path.join(globalRoot, 'skill-index.json'),
        `${JSON.stringify({ schemaVersion: 2, generatedAt: nowStr, root: '~/.agents/skills', mode: 'lean-global-base', totalSkills: globalBaseMeta.length, skills: globalBaseMeta }, null, 2)}\n`
      )
      await writeFile(
        path.join(globalRoot, 'SKILL_INDEX.md'),
        formatIndexMarkdown(
          '全局核心底座技能索引 (`~/.agents/skills`)',
          `- 更新时间：${nowStr}\n- 全局底座数：**${globalBaseMeta.length}**（其余领域技能通过各工作区 \`.agents/skills.json\` 从 \`~/workspace/code/dongfang/dfhis-skills/skills\` 按需挂载，非 HIS 技能归档于 \`~/workspace/skills-archive\`）`,
          globalBaseMeta,
          './'
        )
      )
    }
  }

  console.log(
    JSON.stringify(
      {
        ok: true,
        mode: checkOnly ? 'check-only' : 'sync',
        ssotSkills: audit.skillMeta.length,
        ssotFiles: audit.totalFiles,
        globalBaseSkills: GLOBAL_BASE_SKILLS.length,
        workspacesValidated: workspaceStatus.length
      },
      null,
      2
    )
  )
}

main().catch((err) => {
  console.error(err instanceof Error ? err.message : String(err))
  process.exitCode = 1
})
