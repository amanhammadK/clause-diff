# contract-analyzer-agent

AI agent for contract review and risk analysis

## Quick Start

```bash
npm install
cp .env.example .env
# Edit .env with your credentials
npm run dev
```

## Environment Variables

| Variable | Required |
|----------|----------|
| `OPENAI_API_KEY` | Required |

Copy `.env.example` to `.env` and fill in values.


## Tools

- **analyze_contract** — Analyze contract for risks and key clauses
- **extract_terms** — Extract key terms and obligations

## Docker

```bash
docker build -t contract-analyzer-agent .
docker run -p 8080:8080 --env-file .env contract-analyzer-agent
```

## Health Check

```bash
curl http://localhost:8080/health
```

## API

Connect via MCP protocol:
- **SSE endpoint:** `http://localhost:8080/sse`
- **Message endpoint:** `http://localhost:8080/message`

## License

MIT
