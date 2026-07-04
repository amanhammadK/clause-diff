import { z } from "zod";

export const analyzerSchema = z.object({
    contractText: z.string().min(1).describe("The text content of the contract to analyze"),
    targetClauses: z
        .array(z.string())
        .optional()
        .describe("Specific clauses to look for (e.g., 'liability', 'termination')")
});
