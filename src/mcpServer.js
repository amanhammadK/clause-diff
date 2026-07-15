import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { CallToolRequestSchema, ListToolsRequestSchema } from "@modelcontextprotocol/sdk/types.js";
import { analyzeContractSchema, analyzePdfSchema } from "./schemas.js";
import { analyzeContract } from "./analyzer.js";

export const SERVER_NAME = "contract-analyzer-agent";
export const SERVER_VERSION = "2.0.0";

export function createServer() {
    return new Server(
        { name: SERVER_NAME, version: SERVER_VERSION },
        { capabilities: { tools: {} } }
    );
}

export const TOOL_DEFINITIONS = [
    {
        name: "analyze_contract",
        description: "Analyze a legal contract using AI — extracts clauses, assesses risk (1-10), flags missing terms, and generates an executive summary with recommendations.",
        inputSchema: {
            type: "object",
            properties: {
                contractText: { type: "string", description: "Full text of the contract to analyze" },
                contractType: {
                    type: "string",
                    enum: ["NDA", "MSA", "SOW", "EMPLOYMENT", "LEASE", "SLA", "OTHER"],
                    description: "Type of contract"
                },
                extractClauses: {
                    type: "array", items: { type: "string" },
                    description: "Specific clauses to target (e.g. ['Indemnification', 'Termination'])"
                }
            },
            required: ["contractText"]
        }
    },
    {
        name: "analyze_contract_pdf",
        description: "Analyze a PDF contract — accepts base64-encoded PDF, extracts text via LLM, then performs full clause analysis.",
        inputSchema: {
            type: "object",
            properties: {
                pdfBase64: { type: "string", description: "Base64-encoded PDF content" },
                contractType: {
                    type: "string",
                    enum: ["NDA", "MSA", "SOW", "EMPLOYMENT", "LEASE", "SLA", "OTHER"],
                    description: "Type of contract"
                },
                extractClauses: {
                    type: "array", items: { type: "string" },
                    description: "Specific clauses to target"
                }
            },
            required: ["pdfBase64"]
        }
    }
];

export async function handleToolCall(name, args) {
    if (name === "analyze_contract") {
        const parsed = analyzeContractSchema.parse(args);
        return await analyzeContract({
            contractText: parsed.contractText,
            contractType: parsed.contractType,
            extractClauses: parsed.extractClauses
        });
    }

    if (name === "analyze_contract_pdf") {
        const parsed = analyzePdfSchema.parse(args);
        const { extractContractPdf } = await import("./analyzer.js");
        const extractedText = await extractContractPdf(parsed.pdfBase64);
        return await analyzeContract({
            contractText: extractedText,
            contractType: parsed.contractType,
            extractClauses: parsed.extractClauses
        });
    }

    throw new Error(`Unknown tool: ${name}`);
}

export function setupServer() {
    const server = createServer();

    server.setRequestHandler(ListToolsRequestSchema, async () => ({
        tools: TOOL_DEFINITIONS
    }));

    server.setRequestHandler(CallToolRequestSchema, async (request) => {
        try {
            const { name, arguments: args } = request.params;
            const result = await handleToolCall(name, args);
            return { content: [{ type: "text", text: JSON.stringify(result, null, 2) }] };
        } catch (error) {
            if (error.name === "ZodError") {
                throw new Error(`Validation Error: ${error.message}`, { cause: error });
            }
            throw error;
        }
    });

    return server;
}

export async function testToolCall(name, args) {
    const result = await handleToolCall(name, args);
    return { content: [{ type: "text", text: JSON.stringify(result, null, 2) }] };
}
