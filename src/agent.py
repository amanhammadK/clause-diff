import re


class ContractAnalyzerAgent:
    CLAUSE_PATTERNS = {
        "termination": [
            r'(?:termination|terminate|cancel(?:lation)?|end(?:ing)?|expir(?:e|ation))[^.]*\.',
            r'(?:either party may|may terminate|right to terminate)[^.]*\.',
        ],
        "liability": [
            r'(?:liabilit(?:y|ies)|liable|indemnif(?:y|ication)|hold harmless)[^.]*\.',
            r'(?:limit(?:ed)?\s+liability|no\s+liability|total\s+liability)[^.]*\.',
        ],
        "intellectual_property": [
            r'(?:intellectual property|ip|patent|copyright|trademark|trade secret)[^.]*\.',
            r'(?:work.?for.?hire|ownership|assignment of)[^.]*\.',
        ],
        "confidentiality": [
            r'(?:confidential(?:ity)?|non.?disclosure|nda|proprietary|secret)[^.]*\.',
            r'(?:shall not disclose|keep confidential|maintain secrecy)[^.]*\.',
        ],
        "payment": [
            r'(?:payment|compensation|fee|invoice|billing|remuneration)[^.]*\.',
            r'(?:net\s+\d+|payable|due within)[^.]*\.',
        ],
        "governing_law": [
            r'(?:governing law|jurisdiction|applicable law|venue|dispute resolution|arbitration)[^.]*\.',
        ],
        "warranty": [
            r'(?:warrant(?:y|ies)|guarantee|representation)[^.]*\.',
            r'(?:as.is|no warranty|without warranty)[^.]*\.',
        ],
    }

    RISK_PATTERNS = {
        "unlimited_liability": [
            r'unlimited\s+liabilit',
            r'liable\s+for\s+all',
            'total liability shall exceed',
            'liable without limitation',
        ],
        "auto_renewal": [
            r'auto.?renew',
            r'automatically\s+renew',
            r'renew\s+for\s+(?:successive|additional)\s+term',
        ],
        "penalty_clause": [
            r'penalt(?:y|ies)',
            r'liquidated\s+damages',
            r'early\s+termination\s+fee',
            r'breach\s+penalty',
        ],
        "excessive_term": [
            r'(?:term|duration)\s+of\s+(\d+)\s+years?',
        ],
        "non_compete": [
            r'non.?compete',
            r'shall not compete',
            r'refrain from competing',
        ],
        "ip_assignment": [
            r'(?:assign|assignment)\s+(?:of\s+)?(?:all|any)\s+(?:ip|intellectual property|rights)',
            r'work.?for.?hire',
            r'all\s+(?:work|inventions|discoveries)\s+(?:shall|will)\s+belong',
        ],
        "broad_indemnification": [
            r'indemnif(?:y|ies)\s+(?:company|client|provider)\s+(?:for|against)\s+(?:all|any)',
            r'hold\s+harmless\s+(?:for|against)\s+(?:all|any)',
        ],
    }

    CLAUSE_WEIGHTS = {
        "termination": 1.0,
        "liability": 1.5,
        "intellectual_property": 1.2,
        "confidentiality": 1.0,
        "payment": 1.0,
        "governing_law": 0.8,
        "warranty": 1.0,
    }

    RISK_WEIGHTS = {
        "unlimited_liability": 25,
        "auto_renewal": 15,
        "penalty_clause": 20,
        "excessive_term": 10,
        "non_compete": 15,
        "ip_assignment": 15,
        "broad_indemnification": 20,
    }

    def analyze(self, contract_text: str) -> dict:
        text_lower = contract_text.lower()

        clauses = self._extract_clauses(text_lower)
        risks = self._detect_risks(text_lower)
        risk_score = self._compute_risk_score(risks, clauses)
        risk_level = self._risk_level(risk_score)
        summary = self._generate_summary(clauses, risks, risk_level)

        return {
            "risk_level": risk_level,
            "risk_score": round(risk_score, 1),
            "flags": risks,
            "clauses": clauses,
            "summary": summary,
        }

    def _extract_clauses(self, text: str) -> dict:
        clauses = {}
        for clause_type, patterns in self.CLAUSE_PATTERNS.items():
            found = []
            for pattern in patterns:
                matches = re.findall(pattern, text, re.IGNORECASE)
                found.extend(matches)
            unique = list(set(s.strip() for s in found if len(s.strip()) > 10))
            clauses[clause_type] = unique[:5]
        return clauses

    def _detect_risks(self, text: str) -> list:
        flags = []
        for risk_type, patterns in self.RISK_PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, text, re.IGNORECASE):
                    label = risk_type.replace("_", " ").title()
                    flags.append(label)
                    break
        return flags

    def _compute_risk_score(self, risks: list, clauses: dict) -> float:
        score = 0.0
        for risk in risks:
            key = risk.lower().replace(" ", "_")
            score += self.RISK_WEIGHTS.get(key, 10)

        missing_weight = 0
        for clause_type, weight in self.CLAUSE_WEIGHTS.items():
            if not clauses.get(clause_type):
                missing_weight += weight * 5

        total = score + missing_weight
        return min(100.0, total)

    def _risk_level(self, score: float) -> str:
        if score >= 70:
            return "High"
        if score >= 40:
            return "Medium"
        return "Low"

    def _generate_summary(self, clauses: dict, risks: list, level: str) -> str:
        clause_count = sum(len(v) for v in clauses.values())
        risk_count = len(risks)

        parts = [f"Contract contains {clause_count} identified clause(s) across {len(clauses)} categories."]
        if risks:
            parts.append(f"Found {risk_count} risk flag(s): {', '.join(risks[:5])}.")
        else:
            parts.append("No major risk patterns detected.")

        parts.append(f"Overall risk assessment: {level}.")
        return " ".join(parts)


if __name__ == "__main__":
    agent = ContractAnalyzerAgent()
    print(agent.analyze("Vendor contract with unlimited liability and auto-renewal clause. Payment net 30."))
