import { z } from "zod";

export const analyzeContractSchema = z.object({
    contractText: z.string().min(10, "Contract text must be at least 10 characters").describe("The full text content of the contract to analyze"),
    contractType: z.enum(["NDA", "MSA", "SOW", "EMPLOYMENT", "LEASE", "SLA", "OTHER"]).optional().describe("The type of contract"),
    extractClauses: z.array(z.string()).optional().describe("Specific clauses to look for (defaults to standard set)")
});

export const analyzePdfSchema = z.object({
    pdfBase64: z.string().min(50, "PDF base64 must be valid").describe("Base64-encoded PDF file content"),
    contractType: z.enum(["NDA", "MSA", "SOW", "EMPLOYMENT", "LEASE", "SLA", "OTHER"]).optional().describe("The type of contract"),
    extractClauses: z.array(z.string()).optional().describe("Specific clauses to look for")
});
