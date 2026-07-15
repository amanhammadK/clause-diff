import { jest } from "@jest/globals";

const mockCreate = jest.fn();

jest.unstable_mockModule("../src/llm.js", () => {
    const mockClient = {
        chat: { completions: { create: mockCreate } }
    };
    return {
        getLLMClient: jest.fn(() => mockClient),
        getModel: jest.fn(() => "gpt-4o-mini")
    };
});

const { testToolCall, TOOL_DEFINITIONS } = await import("../src/mcpServer.js");

describe("Contract Analyzer MCP Server", () => {
    afterEach(() => {
        jest.clearAllMocks();
    });

    it("lists available tools", () => {
        expect(TOOL_DEFINITIONS).toHaveLength(2);
        expect(TOOL_DEFINITIONS[0].name).toBe("analyze_contract");
        expect(TOOL_DEFINITIONS[1].name).toBe("analyze_contract_pdf");
    });

    it("calls analyze_contract tool with valid args", async () => {
        mockCreate.mockResolvedValue({
            choices: [{
                message: {
                    content: JSON.stringify({
                        clauses: [{ name: "Termination", found: true, summary: "30-day notice", riskLevel: "low", text: "text" }],
                        overallRiskLevel: "low",
                        riskScore: 2,
                        missingClauses: [],
                        executiveSummary: "Standard agreement.",
                        keyRecommendations: []
                    })
                }
            }]
        });

        const response = await testToolCall("analyze_contract", {
            contractText: "Test contract text."
        });

        expect(response.content[0].type).toBe("text");
        const data = JSON.parse(response.content[0].text);
        expect(data.riskScore).toBe(2);
    });

    it("rejects analyze_contract with short text", async () => {
        await expect(testToolCall("analyze_contract", {
            contractText: "Hi"
        })).rejects.toThrow(/too_small/);
    });

    it("rejects unknown tool", async () => {
        await expect(testToolCall("unknown_tool", {}))
            .rejects.toThrow("Unknown tool");
    });

    it("calls analyze_contract_pdf with valid args", async () => {
        mockCreate
            .mockResolvedValueOnce({
                choices: [{ message: { content: "Extracted text from PDF" } }]
            })
            .mockResolvedValueOnce({
                choices: [{
                    message: {
                        content: JSON.stringify({
                            clauses: [],
                            overallRiskLevel: "low",
                            riskScore: 1,
                            missingClauses: [],
                            executiveSummary: "PDF contract analyzed.",
                            keyRecommendations: []
                        })
                    }
                }]
            });

        const response = await testToolCall("analyze_contract_pdf", {
            pdfBase64: Buffer.from("fake " + "x".repeat(60)).toString("base64")
        });

        expect(response.content[0].type).toBe("text");
        const data = JSON.parse(response.content[0].text);
        expect(data.executiveSummary).toBe("PDF contract analyzed.");
    });
});
