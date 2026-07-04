import { analyzeContract } from "../src/analyzer.js";

describe("Analyzer Logic", () => {
    it("should flag liability without limitation", () => {
        const result = analyzeContract({
            contractText: "The party shall accept all liability for damages.",
            targetClauses: ["liability"]
        });
        expect(result.riskLevel).toBe("High");
        expect(result.findings[1]).toContain("WARNING");
    });
});
