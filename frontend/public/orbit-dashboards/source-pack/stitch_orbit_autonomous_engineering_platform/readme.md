# ORBIT Stitch dashboard pack


This pack covers 23 navigable ORBIT screens plus the Project Intake and Copilot overlays. Each numbered screen has its own prompt and standalone HTML reference. All example data is synthetic. Individual screens can depict different points in the workflow.

## Generate a screen in Stitch

1. Start an ORBIT project in [Google Stitch](https://stitch.withgoogle.com/). Import [DESIGN.md](DESIGN.md) as the project design system if that option is available.
2. Open one numbered prompt below and paste its contents into Stitch as a single generation request.
3. Attach that screen’s matching HTML file as code context when available. The [Obsidian dashboard screenshot](ORBIT-Obsidian-reference.png) is an optional image reference for the shared shell.
4. Generate one screen at a time in the same Stitch project. Use the same design system for the rest of the screens.

You can open each HTML file locally. The code is a visual prototype with example states and local navigation. Production actions, authentication and API integration are outside the reference files. The HTML embeds its styling and fonts so a single screen can be used as reference by itself. Keep this folder together to navigate between the previews.

[Google’s design-system import overview](https://blog.google/innovation-and-ai/models-and-research/google-labs/stitch-design-md/) · [Google Labs’ documented Markdown and HTML asset types](https://github.com/google-labs-code/stitch-skills/blob/main/plugins/stitch-design/skills/upload-to-stitch/SKILL.md)

## Screen index

| Screen | Stitch prompt | HTML reference |
| --- | --- | --- |
| 01 Executive Dashboard | [Prompt](prompts/01-executive-dashboard.md) | [HTML](html/01-executive-dashboard.html) |
| 02 Project Portfolio | [Prompt](prompts/02-project-portfolio.md) | [HTML](html/02-project-portfolio.html) |
| 03 AI Project Intake | [Prompt](prompts/03-project-intake.md) | [HTML](html/03-project-intake.html) |
| 04 Project Intelligence Report | [Prompt](prompts/04-intelligence-report.md) | [HTML](html/04-intelligence-report.html) |
| 05 Requirements & Acceptance Criteria | [Prompt](prompts/05-requirements.md) | [HTML](html/05-requirements.html) |
| 06 Domain Clarifications | [Prompt](prompts/06-clarifications.md) | [HTML](html/06-clarifications.html) |
| 07 Specification Workspace | [Prompt](prompts/07-specification.md) | [HTML](html/07-specification.html) |
| 08 Project Decisions | [Prompt](prompts/08-project-decisions.md) | [HTML](html/08-project-decisions.html) |
| 09 Architecture Studio | [Prompt](prompts/09-architecture-studio.md) | [HTML](html/09-architecture-studio.html) |
| 10 Implementation Planning | [Prompt](prompts/10-implementation-planning.md) | [HTML](html/10-implementation-planning.html) |
| 11 Resource Allocation | [Prompt](prompts/11-resource-allocation.md) | [HTML](html/11-resource-allocation.html) |
| 12 Workforce Management | [Prompt](prompts/12-workforce.md) | [HTML](html/12-workforce.html) |
| 13 Browser IDE | [Prompt](prompts/13-browser-ide.md) | [HTML](html/13-browser-ide.html) |
| 14 Development Workspace | [Prompt](prompts/14-development-workspace.md) | [HTML](html/14-development-workspace.html) |
| 15 Testing & Quality | [Prompt](prompts/15-testing-quality.md) | [HTML](html/15-testing-quality.html) |
| 16 Deployment & Local Preview | [Prompt](prompts/16-deployment-preview.md) | [HTML](html/16-deployment-preview.html) |
| 17 Project Activity & Audit Trail | [Prompt](prompts/17-activity-audit.md) | [HTML](html/17-activity-audit.html) |
| 18 AI Execution History | [Prompt](prompts/18-ai-execution-history.md) | [HTML](html/18-ai-execution-history.html) |
| 19 ORBIT Copilot | [Prompt](prompts/19-orbit-copilot.md) | [HTML](html/19-orbit-copilot.html) |
| 20 AI Agent Executions | [Prompt](prompts/20-ai-agents.md) | [HTML](html/20-ai-agents.html) |
| 21 MCP Integrations | [Prompt](prompts/21-mcp-integrations.md) | [HTML](html/21-mcp-integrations.html) |
| 22 Durable Background Jobs | [Prompt](prompts/22-background-jobs.md) | [HTML](html/22-background-jobs.html) |
| 23 Model Evaluations | [Prompt](prompts/23-model-evaluations.md) | [HTML](html/23-model-evaluations.html) |
| 24 Governance & Knowledge Evidence | [Prompt](prompts/24-governance.md) | [HTML](html/24-governance.html) |
| 25 AI Provider Settings | [Prompt](prompts/25-ai-settings.md) | [HTML](html/25-ai-settings.html) |
