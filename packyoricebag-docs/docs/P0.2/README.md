# PackYoRiceBag — P0.2 Repository Structure and Development Standards

Status: **Proposed** (P0.2 deliverable, derived from accepted P0.1 ADRs)
Audience: implementation agents, architect, project owner
Scope: repository layout, module structure, coding standards, testing,
quality gates, AI-agent contract, continuity protocol — **not implementation**

## Deliverable index

| ID  | Section |
|-----|---------|
| D1  | P0.1 decision extraction |
| D2  | Complete repository tree |
| D3  | Directory responsibility guide |
| D4  | Backend module structure |
| D5  | Frontend module structure |
| D6  | Module dependency matrix |
| D7  | Shared code policy |
| D8  | Naming and coding standards |
| D9  | Domain logic placement guide |
| D10 | Error handling and observability |
| D11 | Documentation structure |
| D12 | Testing strategy and quality gates |
| D13 | Git and AI-agent workflow |
| D14 | Project continuity specification |
| D15 | Repository readiness checklist |

## Reading order for new contributors

1. Read P0.1 D16 (implementation constraints) and P0.2 D16-adjacent sections
   (D8, D9, D13, D14) fully.
2. Read D2, D3, D4, D5, D6, D7 to understand where code goes.
3. Read D12 before submitting any code.

The P0.1 architecture is authoritative. Where P0.2 seems to contradict P0.1,
P0.1 wins. Where P0.2 adds detail P0.1 did not specify, P0.2 is
authoritative until superseded by an ADR amendment.
