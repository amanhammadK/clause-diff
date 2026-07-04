/**
 * Generates a mock analysis of a contract
 * @param {Object} args Arguments
 * @returns {Object} Result
 */
export function analyzeContract({
    contractText,
    targetClauses = ["termination", "liability", "confidentiality"]
}) {
    const textLower = contractText.toLowerCase();
    const findings = [];
    let riskLevel = "Low";

    targetClauses.forEach((clause) => {
        if (textLower.includes(clause.toLowerCase())) {
            findings.push(`Found mention of ${clause}`);
            if (
                clause.toLowerCase() === "liability" &&
                !textLower.includes("limitation of liability")
            ) {
                riskLevel = "High"; // High risk if liability is mentioned but not limited
                findings.push("WARNING: Liability clause found without explicit limitation.");
            }
        }
    });

    if (findings.length === 0) {
        findings.push("No target clauses found in the provided text.");
    }

    return {
        analyzedLength: contractText.length,
        riskLevel,
        findings,
        status: "Analyzed"
    };
}
