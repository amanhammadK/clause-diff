import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { CallToolRequestSchema, ListToolsRequestSchema } from "@modelcontextprotocol/sdk/types.js";
import { analyzeContractSchema } from "./schemas.js";

export class ContractAnalyzerServer {
    constructor() {
        this.server = new Server(
            {
                name: "contract-analyzer-agent",
                version: "1.0.0"
            },
            {
                capabilities: {
                    tools: {}
                }
            }
        );

        this.setupHandlers();
    }

    setupHandlers() {
        this.server.setRequestHandler(ListToolsRequestSchema, async () => {
            return {
                tools: [
                    {
                        name: "analyze_contract",
                        description: "Simulate analyzing a legal contract.",
                        inputSchema: {
                            type: "object",
                            properties: {
                                contractText: { type: "string" },
                                contractType: {
                                    type: "string",
                                    enum: ["NDA", "MSA", "SOW", "EMPLOYMENT", "OTHER"]
                                }
                            },
                            required: ["contractText", "contractType"]
                        }
                    }
                ]
            };
        });

        this.server.setRequestHandler(CallToolRequestSchema, async (request) => {
            try {
                if (request.params.name === "analyze_contract") {
                    const args = analyzeContractSchema.parse(request.params.arguments);

                    const text = args.contractText.toLowerCase();

                    let riskLevel = "low";
                    const flaggedClauses = [];

                    if (
                        text.includes("indemnify") ||
                        text.includes("liability") ||
                        text.includes("perpetuity")
                    ) {
                        riskLevel = "high";
                        flaggedClauses.push({
                            type: "Liability/Indemnification",
                            message: "Contains high-risk liability or indemnification language.",
                            severity: "high"
                        });
                    }

                    if (text.includes("auto-renew") || text.includes("automatic renewal")) {
                        if (riskLevel === "low") riskLevel = "medium";
                        flaggedClauses.push({
                            type: "Renewal Terms",
                            message: "Contract contains an auto-renewal clause.",
                            severity: "medium"
                        });
                    }

                    const mockData = {
                        contractType: args.contractType,
                        overallRiskLevel: riskLevel,
                        flaggedClauses,
                        summary: `Simulated analysis of ${args.contractType} completed. Found ${flaggedClauses.length} clauses of interest.`
                    };

                    return {
                        content: [{ type: "text", text: JSON.stringify(mockData, null, 2) }]
                    };
                }

                throw new Error(`Unknown tool: ${request.params.name}`);
            } catch (error) {
                if (error.name === "ZodError") {
                    throw new Error(`Validation Error: ${error.message}`, { cause: error });
                }
                throw error;
            }
        });
    }

    getServer() {
        return this.server;
    }
}
