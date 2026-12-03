# SLES 16.1 docbuild: LLM Output Evaluation

**Date:** December 2, 2026  
**Project:** docbuild-llms-eval (openSUSE Hack Week 26)  
**Tested:** openSUSE/docbuild 0.32.0 (main at 52df7b727), SLES 16.1 en-us  
**Tracking issue:** [docbuild-llms-eval #5](https://github.com/ImamWahyudiz/docbuild-llms-eval/issues/5)

## 1. Summary

We built four SLES 16.1 deliverables with geekodoc validation enabled and checked the output intended for LLMs: DC-SLE-comparison, DC-SLE-os-identification, DC-SLES-klp and DC-SLES-ansible-roles.

- **HTML to Markdown conversion works well.** All 12 Markdown files are covered. The 8 non-license files use 64.1% to 92.0% fewer tokens than their HTML versions (81.9% on average). We found no lost code blocks, tables, admonitions, headings or main-page table of contents entries, and no missing alternate or index link tags.
- **Navigation tasks passed.** All 3 benchmark tasks reached the expected document in one hop, after we added simple word-form matching and better first-hop scoring.
- **The combined llms.txt file needs fixing.** When several deliverables are built, entries and headers are repeated ([docbuild #856](https://github.com/openSUSE/docbuild/issues/856)). Our test file had 87 entries for 12 unique URLs, which lowered the overall grade to F (50.0 / 100).

## 2. Test Setup

| Component | Version |
| :--- | :--- |
| Operating system | openSUSE Tumbleweed 20261127 |
| geekodoc | 2.3.1.1-44.1 |
| DAPS | 4.0~beta19-1.1 |
| docbuild | 0.32.0, including PRs #833, #842, #851, #854 and #855 |
| docbuild-llms-eval | main at 6b5a736, including PRs #24 and #26 |

All four deliverables built in 42.18 seconds:

```bash
docbuild --env-config etc/docbuild/env.quickstart.toml build run sles/16.1/en-us
```

## 3. Audit Results

```bash
docbuild-eval audit ~/Documents/docbuild/target/docs \
  --html-dir ~/Documents/docbuild/target/en-us/sles/16.1/html \
  --exclude doc-gfdl-license.html \
  -f markdown -o /tmp/sles16_full_audit.md \
  --export sarif=/tmp/sles16_full_audit.sarif \
  --export json=/tmp/sles16_full_audit.json \
  --export junit=/tmp/sles16_full_audit.xml \
  --export csv=/tmp/sles16_full_audit.csv
```

The audit did not pass, with **75 errors, 30 warnings and 58 informational notes**. File coverage was 100%.

![SLES 16.1 Layer 1 audit output](assets/sles16-audit-cli.png)

### Token savings per file

| Deliverable | File | Markdown tokens | HTML tokens | Savings |
| :--- | :--- | ---: | ---: | ---: |
| SLE-comparison | index.md | 6,604 | 26,991 | 75.5% |
| | rh-migration-guide-sle16.md | 142 | 1,368 | 89.6% |
| | doc-gfdl-license.md | 5,104 | - | - |
| SLE-os-identification | index.md | 1,183 | 6,471 | 81.7% |
| | rh-identifying-os.md | 105 | 1,178 | 91.1% |
| | doc-gfdl-license.md | 5,103 | - | - |
| SLES-ansible-roles | index.md | 10,724 | 29,866 | 64.1% |
| | rh-ansible.md | 94 | 1,182 | 92.0% |
| | doc-gfdl-license.md | 5,109 | - | - |
| SLES-klp | index.md | 2,318 | 7,807 | 70.3% |
| | rh-klp.md | 109 | 1,245 | 91.2% |
| | doc-gfdl-license.md | 5,109 | - | - |

None of the Markdown files had findings of their own. License files show `-` for HTML tokens because `--exclude doc-gfdl-license.html` skips HTML comparison during the audit.

## 4. Benchmark Results

```bash
docbuild-eval bench ~/Documents/docbuild/target/docs \
  --tasks tests/fixtures/sles16_benchmark_tasks.yaml \
  --html-dir ~/Documents/docbuild/target/en-us/sles/16.1/html \
  --out reports/sles16_scorecard.html -f markdown
```

| Task | Expected document | Hops | Result |
| :--- | :--- | ---: | :--- |
| sles-os-id | SLE-os-identification/index.md | 1 | Pass |
| sles-ansible-pkg | SLES-ansible-roles/index.md | 1 | Pass |
| sles-ansible-dir | SLES-ansible-roles/index.md | 1 | Pass |

The overall score was 50.0 / 100 (grade F). This is because the duplicate URL errors reduce the audit part of the score to zero. Average token savings in the benchmark were 68.4% across all 12 files, including the license pages.

![SLES 16.1 AI-Readiness HTML Scorecard](assets/sles16-scorecard.png)

## 5. Findings and Upstream Status

| Finding | Count | Status |
| :--- | :--- | :--- |
| Duplicate URLs and headers in llms.txt | 75 errors, 1 warning | Open: [#856](https://github.com/openSUSE/docbuild/issues/856) |
| Page titles with an empty name before the product | 29 warnings | Open: [#857](https://github.com/openSUSE/docbuild/issues/857) |
| Redirect and license pages listed by default | 58 notes | Open: [#857](https://github.com/openSUSE/docbuild/issues/857) |
| Raw category IDs shown instead of names | 0 (previously 12) | Fixed in PR #855 |
| Missing deliverable configuration for SLES 16.1 | Resolved | Fixed in PR #851 |
| Main-page table of contents preserved | No losses found | Verified, PR #842 |

## 6. Why the Error Count Went Up

| Run | docbuild | Setup | H1 headers | Entries (unique) | Duplicate URLs | Raw category IDs |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: |
| 1 | 0.31.0 (d162ff4c7) | build llms, 2 deliverables, clean folder | 2 | 4 (4) | 0 | 0 |
| 2 | 0.31.0 (d162ff4c7) | build run, 4 deliverables, clean folder | 4 | 39 (12) | 27 | 12 |
| 3 | 0.32.0 (52df7b727) | build run, 4 deliverables, old llms.txt kept | 8 | 87 (12) | 75 | 0 |

The increase from 27 to 75 errors did not come from the recent PRs (#842, #851, #855). In run 3, the old llms.txt was not deleted, so another 4 headers and 48 entries were added to it. The related warnings and notes grew for the same reason: empty titles from 10 to 29, and redirect or license entries from 14 to 58.

A single clean build still produces 27 duplicate URLs and 4 H1 headers, so the underlying issue (#856) remains.

## 7. Suggested Next Steps

1. **Generate llms.txt entries per deliverable ([#856](https://github.com/openSUSE/docbuild/issues/856)).** This would avoid rescanning other deliverables' folders, overwriting their categories and adding duplicate headers or entries.
2. **Skip or clean up supporting pages ([#857](https://github.com/openSUSE/docbuild/issues/857)).** License pages (about 20,400 Markdown tokens across the four deliverables) and redirect pages could be left out by default. Empty titles could also use a fallback.
3. **Consider offering the audit tool to docbuild ([#800](https://github.com/openSUSE/docbuild/issues/800)).** It could serve as a quality check during builds. It does not depend on MCP or LLM libraries and supports several report formats.
