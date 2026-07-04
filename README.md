# Contract Analyzer Agent MCP Server

A professional-grade Model Context Protocol (MCP) server that analyzes contracts for target clauses and risk factors.

## Features

- **Automated Analysis**: Finds mentions of specific clauses and flags potential risks (e.g., liability without limitation).
- **Validation**: Strict schema validation using `zod`.
- **Testing**: Includes `jest` tests.
- **Code Quality**: Enforced via `eslint` and `prettier`.

## Tools

### `analyze_contract`
Analyze a contract text for specific clauses and risk factors.

**Arguments:**
- `contractText` (string): The text content of the contract to analyze.
- `targetClauses` (array of strings, optional): Specific clauses to look for (e.g., 'liability', 'termination'). Default is ["termination", "liability", "confidentiality"].

## Usage with Claude Desktop

Add this to your `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "contract-analyzer": {
      "command": "node",
      "args": [
        "E:/Projects/nxm-project75-state/contract-analyzer-agent/index.js"
      ]
    }
  }
}
```

## Development

```bash
# Install dependencies
npm install

# Run tests
npm test

# Run linter
npm run lint

# Format code
npm run format
```
