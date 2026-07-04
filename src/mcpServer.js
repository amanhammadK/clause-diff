import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { analyzerSchema } from "./schemas.js";
import { analyzeContract } from "./analyzer.js";

/**
 * Sets up and returns the MCP Server instance
 * @returns {McpServer}
 */
export function setupServer() {
    const server = new McpServer({
        name: "contract-analyzer-agent",
        version: "1.0.0"
    });

    server.tool(
        "analyze_contract",
        "Analyze a contract text for specific clauses and risk factors",
        analyzerSchema.shape,
        async (args) => {
            try {
                const result = analyzeContract(args);
                return {
                    content: [
                        {
                            type: "text",
                            text: JSON.stringify(result, null, 2)
                        }
                    ]
                };
            } catch (err) {
                return {
                    content: [
                        {
                            type: "text",
                            text: `Analysis failed: ${err.message}`
                        }
                    ],
                    isError: true
                };
            }
        }
    );

    return server;
}
