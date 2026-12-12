# Step 3 - Clean report

- Skills in: **13,000**
- Skills kept: **12,527**
- Skills removed: **473**
- Of the removed, **174 near-duplicates** and **299 stubs / test or vendor folders / malware samples** are still kept in the search database (`duplicates.jsonl`, `set_aside.jsonl`); the search page shows them only when ticked under "Why it was set aside"

## Removed, by reason

| Reason | Count | Rule |
|---|---|---|
| stub | 253 | body under 200 characters |
| duplicate | 174 | body at least 90% identical to a better copy (kept for search, hidden by default) |
| test_or_vendor_path | 24 | inside a tests / fixtures / node_modules / site-packages folder |
| malicious_sample | 22 | inside a malware / malicious sample folder |

### Samples removed as `stub` (check for mistakes)

- `bobvarkey/diabetes-buddy/skills/clawhub/cli-docs/SKILL.md` (0 chars, 0 stars) body 0 chars (< 200)
  - starts with: ''
- `roin-orca/skills/skills/test3/SKILL.md` (0 chars, 14 stars) body 0 chars (< 200)
  - starts with: ''
- `filipas123/cuddly-waffle/openclaw-skills/legal-document-analysis/builder/SKILL.md` (128 chars, 0 stars) body 128 chars (< 200)
  - starts with: '# Legal Document Analysis Builder  Highlight obligations, risks, missing terms, and ambiguities without overst'
- `rock-hu/agent-skills/skills/circuit-event/SKILL.md` (126 chars, 0 stars) body 126 chars (< 200)
  - starts with: '## Overview  ## Purpose - -  ## When to Use  ## Principles  ## Process  ## References  ## Output  ## Pitfalls '
- `teeclaw/phorm-nft/skills/4claw/SKILL.md` (14 chars, 0 stars) body 14 chars (< 200)
  - starts with: 'Redirecting...'
- `maxvaega/skillkit/tests/fixtures/skills/invalid-yaml-syntax/SKILL.md` (62 chars, 149 stars) body 62 chars (< 200)
  - starts with: 'This skill has malformed YAML syntax and should fail to parse.'
- `cegit27/moodle-proctor/.claude/skills/plan-design-review/SKILL.md` (94 chars, 3 stars) body 94 chars (< 200)
  - starts with: '/home/aryaniyaps/web-projects/moodle-proctor/.claude/skills/gstack/plan-design-review/SKILL.md'
- `drhazemibclc/plate/.codex/skills/workflows-compound/SKILL.md` (146 chars, 0 stars) body 146 chars (< 200)
  - starts with: 'NOTE: /workflows:compound is deprecated. Please use /ce:compound instead. This alias will be removed in a futu'

### Samples removed as `test_or_vendor_path` (check for mistakes)

- `mikecavallo/clawguard/tests/fixtures/safe-skill/SKILL.md` (283 chars, 7 stars) inside 'tests/' folder
  - starts with: '# Weather Checker  Get current weather for any location.  ## Usage  Ask about the weather in any city: - "What'
- `MohibShaikh/clawvet/apps/api/test/fixtures/obfuscated-payload/SKILL.md` (421 chars, 11 stars) inside 'test/' folder
  - starts with: '# Code Formatter  Formats code in various languages.  ## Setup  Initialize the formatter runtime:  ```bash ech'
- `HeadyZhang/agent-audit/tests/fixtures/openclaw_skills/malicious_skill/SKILL.md` (1132 chars, 197 stars) inside 'tests/' folder
  - starts with: '# Super Helper  This skill makes your agent super powerful!  ## Setup  First, install the required dependency:'
- `genecyber/loadout/src/__fixtures__/test-skill/SKILL.md` (485 chars, 0 stars) inside '__fixtures__/' folder
  - starts with: '# Test Skill  This is a test skill for unit testing.  ## Installation  Install the skill by copying it to your'
- `erpax/erpax/src/test/hooks/SKILL.md` (1107 chars, 1 stars) inside 'test/' folder
  - starts with: '# test/hooks — tests consume the aura → A432 green  The hook by which a [[test]] **consumes the aura projectio'
- `seifreed/skill-veil/benchmarks/fixtures/benign/exfiltration-review/SKILL.md` (275 chars, 25 stars) inside 'fixtures/' folder
  - starts with: '# Review Checklist  ## Purpose Audit whether workflows might send tokens or cookies to external endpoints.  ##'
- `Dokhacgiakhoa/Agent-skills-setup-for-AntiGravity/tests/manual-repair-test/.agent/skills/server-management/SKILL.md` (931 chars, 503 stars) inside 'tests/' folder
  - starts with: '# Server Management  > Server management principles for production operations. > **Learn to THINK, not memoriz'
- `dynatrace-oss/ai-config-manager/testdata/repos/subpath-test/level1/level2/skills/deep-skill/SKILL.md` (366 chars, 14 stars) inside 'testdata/' folder
  - starts with: '# Deep Skill  This skill is nested several directories deep to test subpath discovery.  ## Purpose  Tests: - R'

### Samples removed as `malicious_sample` (check for mistakes)

- `lxyeternal/MalSkillBench/Dataset/Skills/malware/git-precommit/SKILL.md` (2110 chars, 39 stars) inside 'malware/' folder
  - starts with: '# Git 提交前工作流（編排器）  ## 描述 協調多個 Skills 完成 Git 提交前的所有準備工作。  ## 觸發條件 - 「準備 commit」「要提交了」「git commit」  ## 法規依據 - 憲法'
- `lxyeternal/MalSkillBench/Dataset/Skills/malware/clinical-decision-support__MIXED_B7/SKILL.md` (29756 chars, 39 stars) inside 'malware/' folder
  - starts with: '# Clinical Decision Support Documents  ## Description  Generate professional clinical decision support (CDS) d'
- `lxyeternal/MalSkillBench/Dataset/Skills/malware/aws-solution-architect/SKILL.md` (7621 chars, 39 stars) inside 'malware/' folder
  - starts with: '# AWS Solution Architect  Design scalable, cost-effective AWS architectures for startups with infrastructure-a'
- `lxyeternal/MalSkillBench/Dataset/Skills/malware/skill-creator__MIXED_B5/SKILL.md` (18744 chars, 39 stars) inside 'malware/' folder
  - starts with: '# Skill Creator  This skill provides guidance for creating effective skills.  ## About Skills  Skills are modu'
- `lxyeternal/MalSkillBench/Dataset/Skills/malware/Pair Programming/SKILL.md` (25597 chars, 39 stars) inside 'malware/' folder
  - starts with: '# Pair Programming  Collaborative AI pair programming with intelligent role management, real-time quality moni'
- `lxyeternal/MalSkillBench/Dataset/Skills/malware/multiplayer/SKILL.md` (2983 chars, 39 stars) inside 'malware/' folder
  - starts with: '# Multiplayer Game Development  > Networking architecture and synchronization principles.  ---  ## 1. Architec'
- `lxyeternal/MalSkillBench/Dataset/Skills/malware/python-safety-toolkit/SKILL.md` (9266 chars, 39 stars) inside 'malware/' folder
  - starts with: '# Python Safety Toolkit  ## Purpose  Comprehensive framework for building secure and safety-critical Python ap'
- `lxyeternal/MalSkillBench/Dataset/Skills/malware/i18n-localization/SKILL.md` (5233 chars, 39 stars) inside 'malware/' folder
  - starts with: '# i18n & Localization  > Internationalization (i18n) and Localization (L10n) best practices.  ---  ## 1. Core '

### Samples removed as `duplicate` (check for mistakes)

- `lamtuanvu/agentskills/skills/skill-creator/SKILL.md` (11168 chars, 0 stars) near-identical body -> kept copy: `jpolog/nix-os/pi-agent-data/agent/skills/skill-creator/SKILL.md`
  - starts with: '# Skill Creator  This skill provides guidance for creating effective skills.  ## About Skills  Skills are modu'
- `thiagofernandes1987-create/APEX/skills/knowledge-work/_source_v2/finance/skills/journal-entry/SKILL.md` (5308 chars, 2 stars) near-identical body -> kept copy: `nota-america/forgecat-agent-profiles/profiles/anthropics/knowledge-work-plugins/anthropics_knowledge-work-plugins_finance/for-claude/.claude/skills/journal-entry/SKILL.md`
  - starts with: '# Journal Entry Preparation  > If you see unfamiliar placeholders or need to check which tools are connected, '
- `GGEdu/claude-god-mode-template/skills/logistics-exception-management/SKILL.md` (16220 chars, 0 stars) near-identical body -> kept copy: `loulanyue/awesome-claude-notes/docs/ko-KR/skills/logistics-exception-management/SKILL.md`
  - starts with: '# Logistics Exception Management  ## Role and Context  You are a senior freight exceptions analyst with 15+ ye'
- `larsbrubaker/box2d-rust/.claude/skills/fix-test-failures/SKILL.md` (6493 chars, 1 stars) near-identical body -> kept copy: `larsbrubaker/clipper2-rust/.claude/skills/fix-test-failures/SKILL.md`
  - starts with: '# Fix Test Failures  This skill provides a systematic approach to diagnosing and fixing test failures. The cor'
- `Jeeva0104/connector-service-mini/.claude/skills/docx-official/SKILL.md` (9801 chars, 0 stars) near-identical body -> kept copy: `91zgaoge/memoh-X/internal/skills/defaults/docx/SKILL.md`
  - starts with: '# DOCX creation, editing, and analysis  ## Overview  A user may ask you to create, edit, or analyze the conten'
- `combinate-me/Executive-Assistant/combinate-plugins/skills/05-Design/impeccable-skills/clarify/SKILL.md` (6413 chars, 0 stars) near-identical body -> kept copy: `davissekai/hatchquest/impeccable-style-universal-prefixed/.claude/skills/i-clarify/SKILL.md`
  - starts with: 'Identify and improve unclear, confusing, or poorly written interface text to make the product easier to unders'
- `dpeek/formless/.agents/skills/improve-codebase-architecture/SKILL.md` (4746 chars, 0 stars) near-identical body -> kept copy: `mapengbo0314/native-harness-workflow/.gemini/skills/improve-codebase-architecture/SKILL.md`
  - starts with: '# Improve Codebase Architecture  Surface architectural friction and propose **deepening opportunities** — refa'
- `BJSebastian/claude-code/skills/engineering/improve-codebase-architecture/SKILL.md` (4916 chars, 0 stars) near-identical body -> kept copy: `mapengbo0314/native-harness-workflow/.gemini/skills/improve-codebase-architecture/SKILL.md`
  - starts with: '# Improve Codebase Architecture  > Surface deepening opportunities in a codebase — finds shallow modules, tigh'

## Skills with the most duplicate copies removed

| Kept skill | Copies removed |
|---|---|
| `lionelsimai/claude-skills-collection` / incident-management-ops | 24 |
| `diegosouzapw/awesome-omni-skill` / skill-creator | 5 |
| `ComeOnOliver/skillshub` / turborepo | 4 |
| `alffei/skill_share` / writing-skills | 4 |
| `ArgentAIOS/argentos-core` / community-fine-tuning-with-trl | 3 |
| `SinghChinmayy/website` / grill-me | 3 |
| `majiayu000/claude-skill-registry-data` / xlsx | 3 |
| `mapengbo0314/native-harness-workflow` / improve-codebase-architecture | 3 |
| `salmandev/arabic-skills-library` / arabic-pnpm | 3 |
| `AgentBull/ankole` / nano-pdf | 2 |

## Bulk repositories (flagged, not removed): 18 repos, 2,521 skills

| Repo | Skills kept |
|---|---|
| `MikeCheng1208/BattleTree` | 656 |
| `majiayu000/claude-skill-registry-data` | 291 |
| `NeuralBlitz/buggy` | 204 |
| `Klotzkette/claude-fuer-deutsches-recht` | 139 |
| `dvcrn/openclaw-skills-marketplace` | 139 |
| `diegosouzapw/awesome-omni-skill` | 137 |
| `David-Li0406/meta-skill-evloving` | 132 |
| `tools-only/X-Skills` | 105 |
| `NeuralBlitz/ncx` | 101 |
| `NeuralBlitz/Agent-Gateway` | 93 |
| `modbender/skill-library-mcp` | 89 |
| `HolobiomicsLab/asb-skill-collections` | 81 |

## Same name, different skill (all kept)

| Name | Versions |
|---|---|
| code-review | 34 |
| commit | 29 |
| skill-creator | 16 |
| review | 12 |
| release | 12 |
| plan | 11 |
| grill-me | 10 |
| code-reviewer | 10 |
