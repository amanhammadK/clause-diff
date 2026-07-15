# Contract Analyzer Agent

**LLM-powered legal contract analysis MCP server** — extract clauses, assess risk, flag missing terms, and generate executive summaries with actionable recommendations.

Sellable as a standalone MCP agent or integrated into legal-tech workflows on [nxm.io](https://nxm.io). Supports OpenAI and any LLM backend via LiteLLM proxy.

---

## What It Does

| Capability | Description |
|-----------|-------------|
| Clause Extraction | Identifies 15+ clause types: Indemnification, Termination, Liability, Non-Compete, Data Protection, Governing Law, Force Majeure, Payment Terms, SLA, Warranty, Confidentiality, IP Rights, Audit Rights, Insurance, Dispute Resolution |
| Risk Scoring | Scores each clause and the overall contract on a 1-10 risk scale |
| Missing Clause Detection | Flags standard clauses that are absent from the contract |
| Executive Summary | Generates a plain-English summary of the contract's key points |
| Recommendations | Provides actionable legal recommendations |
| PDF Analysis | Accepts base64-encoded PDF contracts, extracts text via LLM, then performs full analysis |
| Multi-format | Supports NDA, MSA, SOW, Employment, Lease, SLA, and Other contract types |

---

## Architecture

```
User/MCP Client
      |
      v
   MCP Server (stdio)  ────  Tool: analyze_contract
      |                         Tool: analyze_contract_pdf
      v
   Handler (handleToolCall)  ──  Zod validation
      |
      v
   Analyzer (analyzeContract) ──  OpenAI SDK / LiteLLM
      |
      v
   LLM Response ──  JSON parse ──  Structured result
```

---

## Tools

### 1. `analyze_contract`

Analyze a legal contract from raw text.

**Input:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `contractText` | string | yes | Full text of the contract (min 10 chars) |
| `contractType` | enum | no | `NDA`, `MSA`, `SOW`, `EMPLOYMENT`, `LEASE`, `SLA`, `OTHER` |
| `extractClauses` | string[] | no | Specific clauses to target (e.g. `["Indemnification", "Termination"]`) |

**Output:**

```json
{
  "clauses": [
    {
      "name": "Indemnification",
      "found": true,
      "summary": "Party A indemnifies Party B against third-party claims",
      "riskLevel": "medium",
      "text": "Party A shall indemnify..."
    }
  ],
  "overallRiskLevel": "medium",
  "riskScore": 5,
  "missingClauses": ["Non-Compete", "Data Protection"],
  "executiveSummary": "This is a standard service agreement with moderate risk.",
  "keyRecommendations": ["Add data protection clause"],
  "analyzedLength": 1240,
  "contractType": "MSA",
  "analyzedAt": "2026-07-15T10:30:00Z"
}
```

### 2. `analyze_contract_pdf`

Analyze a contract from a base64-encoded PDF. Extracts text via LLM first, then performs the same full analysis.

---

## Installation

### Prerequisites

- Node.js 18+
- An OpenAI API key (or LiteLLM proxy URL)

### Setup

```bash
# Clone the repository
git clone https://github.com/amanhammadK/contract-analyzer-agent.git
cd contract-analyzer-agent

# Install dependencies
npm install

# Configure environment
cp .env.example .env
# Edit .env and add your OPENAI_API_KEY

# Start the MCP server
npm start
```

The server listens on stdio for MCP protocol messages.

---

## Configuration

| Env Variable | Required | Default | Description |
|-------------|----------|---------|-------------|
| `OPENAI_API_KEY` | Yes* | — | OpenAI API key |
| `LITELLM_BASE_URL` | No | — | Base URL for LiteLLM proxy (e.g. `http://localhost:4000`) |
| `LITELLM_API_KEY` | No* | — | API key for LiteLLM proxy |
| `LLM_MODEL` | No | `gpt-4o-mini` | Model name to use |

*Either `OPENAI_API_KEY` or `LITELLM_API_KEY` + `LITELLM_BASE_URL` must be set.

---

## Usage Examples

### Via MCP Client (Claude Desktop, etc.)

```json
{
  "method": "tools/call",
  "params": {
    "name": "analyze_contract",
    "arguments": {
      "contractText": "This Agreement is entered into by Party A and Party B. Party A shall indemnify Party B against any claims arising from...",
      "contractType": "MSA",
      "extractClauses": ["Indemnification", "Termination"]
    }
  }
}
```

### Programmatic (within Node.js)

```js
import { setupServer } from "./src/mcpServer.js";
const server = setupServer();
// Connect to transport and use
```

---

## Development

```bash
# Run tests
npm test

# Run linter
npm run lint

# Format code
npm run format
```

---

## Use Cases

- **Legal teams** — Quickly assess incoming contracts before signing
- **Procurement** — Standardize vendor contract review
- **Startups** — Review NDAs, MSAs, and SOWs without a lawyer on retainer
- **Marketplaces** — Automate contractor agreement screening

---

## Pricing

Suggested marketplace price: **$45 - $100** (one-time or subscription via nxm.io)

---

## License

MIT
