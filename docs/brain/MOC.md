# Project Knowledge Map of Contents (MOC)

> Auto-generated project second brain index. Run `python3 pm_brain.py reindex` to refresh.

## 1. Systems Architecture
| System | Status | Tags | Dependencies | Research |
| :--- | :--- | :--- | :--- | :--- |
| [[ai-fact-check-engine|AI Fact-Check Engine]] | `active` | `deepseek`, `openai-sdk`, `vision` | [[agent-reach-content-fetcher]] | - |
| [[agent-reach-content-fetcher|Agent Reach Content Fetcher]] | `active` | `agent-reach`, `youtube`, `web-reader` | - | - |
| [[line-webhook-and-flex-ui|LINE Webhook and Flex UI]] | `active` | `flask`, `line-sdk`, `flex-message` | [[media-hosting-pipeline]], [[ai-fact-check-engine]] | - |
| [[media-hosting-pipeline|Media Hosting Pipeline]] | `active` | `pillow`, `cloudinary`, `images` | - | - |

## 2. System Dependency Diagram
```mermaid
graph TD
    classDef sys fill:#e1f5fe,stroke:#0288d1,stroke-width:2px;
    classDef concept fill:#f3e5f5,stroke:#7b1fa2,stroke-width:1px;
    classDef research fill:#e8f5e9,stroke:#388e3c,stroke-width:1px;
    ai_fact_check_engine["AI Fact-Check Engine"]:::sys
    agent_reach_content_fetcher["Agent Reach Content Fetcher"]:::sys
    line_webhook_and_flex_ui["LINE Webhook and Flex UI"]:::sys
    media_hosting_pipeline["Media Hosting Pipeline"]:::sys
    thai_ai_fact_checking_bot["Thai AI Fact-Checking Bot"]:::concept
    agent_reach_content_fetcher --- 2026_12_10_agent_reach_youtube_and_link_enrichment
    agent_reach_content_fetcher --- 2026_12_10_reach_cache_cooldown_and_prompt_calibration
    agent_reach_content_fetcher --- ai_fact_check_engine
    ai_fact_check_engine --- 2026_12_10_agent_reach_youtube_and_link_enrichment
    ai_fact_check_engine --- 2026_12_10_critical_bugs_fixed_and_unit_tests_added
    ai_fact_check_engine --- 2026_12_10_initial_project_inspection_and_second_brain_setup
    ai_fact_check_engine --- 2026_12_10_reach_cache_cooldown_and_prompt_calibration
    ai_fact_check_engine --- 2026_12_10_reliability_config_validation_wsgi_and_expanded_tests
    ai_fact_check_engine -->|depends on| agent_reach_content_fetcher
    ai_fact_check_engine --- line_webhook_and_flex_ui
    line_webhook_and_flex_ui --- 2026_12_10_critical_bugs_fixed_and_unit_tests_added
    line_webhook_and_flex_ui --- 2026_12_10_initial_project_inspection_and_second_brain_setup
    line_webhook_and_flex_ui --- 2026_12_10_reliability_config_validation_wsgi_and_expanded_tests
    line_webhook_and_flex_ui -->|depends on| ai_fact_check_engine
    line_webhook_and_flex_ui -->|depends on| media_hosting_pipeline
    media_hosting_pipeline --- 2026_12_10_critical_bugs_fixed_and_unit_tests_added
    media_hosting_pipeline --- 2026_12_10_initial_project_inspection_and_second_brain_setup
    media_hosting_pipeline --- 2026_12_10_reliability_config_validation_wsgi_and_expanded_tests
    media_hosting_pipeline --- line_webhook_and_flex_ui
    thai_ai_fact_checking_bot --- agent_reach_content_fetcher
    thai_ai_fact_checking_bot --- ai_fact_check_engine
    thai_ai_fact_checking_bot --- line_webhook_and_flex_ui
    thai_ai_fact_checking_bot --- media_hosting_pipeline
```

## 3. Core Concepts
| Concept | Status | Tags |
| :--- | :--- | :--- |
| [[thai-ai-fact-checking-bot|Thai AI Fact-Checking Bot]] | `active` | `line-bot`, `fact-check`, `thai` |

## 4. Research Tracks & Spikes
| Research Note | Status | Tags | Evaluates Systems |
| :--- | :--- | :--- | :--- |

## 5. Progression & Milestones
| Milestone / Progression Log | Status | Date |
| :--- | :--- | :--- |
| [[2026-12-10-reliability-config-validation-wsgi-and-expanded-tests|Reliability, Config Validation, WSGI, and Expanded Tests]] | `active` | 2026-12-10 |
| [[2026-12-10-reach-cache-cooldown-and-prompt-calibration|Reach Cache, Cooldowns, and Fact-Check Prompt Calibration]] | `active` | 2026-12-10 |
| [[2026-12-10-factcheck-search-tools|On-Demand Web and YouTube Search Tools for Fact-Checking]] | `active` | 2026-12-10 |
| [[2026-12-10-initial-project-inspection-and-second-brain-setup|Initial Project Inspection and Second Brain Setup]] | `active` | 2026-12-10 |
| [[2026-12-10-critical-bugs-fixed-and-unit-tests-added|Critical Bugs Fixed and Unit Tests Added]] | `active` | 2026-12-10 |
| [[2026-12-10-agent-reach-youtube-and-link-enrichment|Agent Reach YouTube and Link Enrichment]] | `active` | 2026-12-10 |
