import { z } from "zod";

export const analyzeContractSchema = z.object({
    contractText: z.string().describe("The text content of the contract"),
    contractType: z
        .enum(["NDA", "MSA", "SOW", "EMPLOYMENT", "OTHER"])
        .describe("The type of contract being analyzed")
});
