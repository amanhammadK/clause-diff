import { chat, extractJSON, isConfigured } from "./llm.js";
export interface ContractAnalysis {
  parties: string[];
  keyTerms: { term: string; value: string }[];
  risks: { clause: string; severity: "high" | "medium" | "low"; note: string }[];
  missingClauses: string[];
}

export async function analyze(text: string, jurisdiction?: string): Promise<ContractAnalysis> {
  const system = "You are a contract lawyer. Identify parties, key terms, risky clauses, and missing protections.";
  const user = `Contract:\n${text}\n\nJurisdiction: ${jurisdiction || "unspecified"}`;
  return extractJSON<ContractAnalysis>(system, user);
}

export async function run(args: any): Promise<any> {
  const analysis = await analyze(args.text, args.jurisdiction);
  return { configured: isConfigured(), ...analysis };
}
