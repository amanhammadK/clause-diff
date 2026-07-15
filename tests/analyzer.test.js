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

const { analyzeContract } = await import("../src/analyzer.js");

describe("Contract Analyzer", () => {
    afterEach(() => {
        jest.clearAllMocks();
    });

    it("parses LLM response into structured analysis", async () => {
        mockCreate.mockResolvedValue({
            choices: [{
                message: {
                    content: JSON.stringify({
                        clauses: [
                            { name: "Indemnification", found: true, summary: "Party A indemnifies Party B", riskLevel: "medium", text: "Party A shall indemnify..." },
                            { name: "Termination", found: true, summary: "30-day notice required", riskLevel: "low", text: "Either party may terminate..." }
                        ],
                        overallRiskLevel: "medium",
                        riskScore: 5,
                        missingClauses: ["Non-Compete", "Data Protection"],
                        executiveSummary: "This is a standard service agreement with moderate risk.",
                        keyRecommendations: ["Add data protection clause", "Review termination notice period"]
                    })
                }
            }]
        });

        const result = await analyzeContract({
            contractText: "This is a test contract with some legal language.",
            contractType: "MSA"
        });

        expect(result.riskScore).toBe(5);
        expect(result.clauses).toHaveLength(2);
        expect(result.missingClauses).toContain("Non-Compete");
        expect(result.analyzedLength).toBeGreaterThan(0);
    });

    it("handles LLM returning empty content", async () => {
        mockCreate.mockResolvedValue({
            choices: [{ message: { content: null } }]
        });

        await expect(analyzeContract({
            contractText: "Test contract text",
            contractType: "NDA"
        })).rejects.toThrow("LLM returned empty response");
    });

    it("handles LLM returning malformed JSON", async () => {
        mockCreate.mockResolvedValue({
            choices: [{ message: { content: "not json at all" } }]
        });

        await expect(analyzeContract({
            contractText: "Test",
            contractType: "OTHER"
        })).rejects.toThrow(SyntaxError);
    });

    it("handles API errors gracefully", async () => {
        mockCreate.mockRejectedValue(new Error("API rate limit exceeded"));

        await expect(analyzeContract({
            contractText: "Test contract for error handling",
            contractType: "SOW"
        })).rejects.toThrow("API rate limit exceeded");
    });

    it("targets specific clauses when provided", async () => {
        mockCreate.mockResolvedValue({
            choices: [{
                message: {
                    content: JSON.stringify({
                        clauses: [{ name: "Indemnification", found: true, summary: "Standard indemnification", riskLevel: "low", text: "text" }],
                        overallRiskLevel: "low",
                        riskScore: 2,
                        missingClauses: [],
                        executiveSummary: "Clean contract.",
                        keyRecommendations: []
                    })
                }
            }]
        });

        const result = await analyzeContract({
            contractText: "Indemnification clause here.",
            contractType: "NDA",
            extractClauses: ["Indemnification"]
        });

        expect(result.clauses[0].name).toBe("Indemnification");
    });

    it("works without contract type specified", async () => {
        mockCreate.mockResolvedValue({
            choices: [{
                message: {
                    content: JSON.stringify({
                        clauses: [],
                        overallRiskLevel: "low",
                        riskScore: 1,
                        missingClauses: [],
                        executiveSummary: "Simple contract.",
                        keyRecommendations: []
                    })
                }
            }]
        });

        const result = await analyzeContract({
            contractText: "Simple agreement text."
        });

        expect(result.contractType).toBe("Unspecified");
    });
});
