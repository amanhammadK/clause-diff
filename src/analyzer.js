import { getLLMClient, getModel } from "./llm.js";

const CLAUSE_CATEGORIES = [
    "Indemnification", "Limitation of Liability", "Termination", "Governing Law",
    "Confidentiality", "Non-Compete", "Data Protection", "Payment Terms",
    "Warranty Disclaimer", "Force Majeure", "Assignment", "Dispute Resolution",
    "Intellectual Property", "Insurance", "Audit Rights"
];

export async function analyzeContract({ contractText, contractType, extractClauses }) {
    const client = getLLMClient();
    const model = getModel();

    const targetClauses = extractClauses && extractClauses.length > 0
        ? extractClauses
        : CLAUSE_CATEGORIES;

    const systemPrompt = `You are a senior legal contract analyst. Analyze the provided contract and return a JSON object with:

1. "clauses": array of objects with:
   - "name": clause name
   - "found": boolean (whether present)
   - "summary": 1-sentence summary of what it says
   - "riskLevel": "low" | "medium" | "high"
   - "text": the exact relevant excerpt from the contract

2. "overallRiskLevel": "low" | "medium" | "high"

3. "riskScore": integer 1-10

4. "missingClauses": array of clause names that are typically expected but not found

5. "executiveSummary": 2-3 sentence plain-language summary

6. "keyRecommendations": array of 2-4 actionable recommendations

Focus on finding these specific clauses: ${targetClauses.join(", ")}.

Contract type: ${contractType || "Unspecified"}`;

    const response = await client.chat.completions.create({
        model,
        messages: [
            { role: "system", content: systemPrompt },
            { role: "user", content: contractText }
        ],
        response_format: { type: "json_object" },
        temperature: 0.1,
        max_tokens: 4000
    });

    const content = response.choices[0]?.message?.content;
    if (!content) throw new Error("LLM returned empty response");

    const result = JSON.parse(content);
    return {
        analyzedLength: contractText.length,
        contractType: contractType || "Unspecified",
        ...result,
        model: response.model,
        analyzedAt: new Date().toISOString()
    };
}

export async function extractContractPdf(pdfBase64) {
    const client = getLLMClient();
    const model = getModel();

    const response = await client.chat.completions.create({
        model,
        messages: [
            {
                role: "system",
                content: "Extract all text from this PDF document. Return the complete text content."
            },
            {
                role: "user",
                content: [
                    {
                        type: "image_url",
                        image_url: { url: `data:application/pdf;base64,${pdfBase64}` }
                    }
                ]
            }
        ],
        max_tokens: 8000
    });

    return response.choices[0]?.message?.content || "";
}
