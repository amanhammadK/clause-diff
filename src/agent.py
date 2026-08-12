import re
import math
from collections import Counter


class ContractAnalyzerAgent:

    CLAUSE_PATTERNS = {
        "termination": [
            r'(?:terminat(?:e|ion|ed|ing)|cancel(?:lation)?|end(?:ing)?|expir(?:e|ation|ed|ing))(?:\s+(?:clause|provision|section|agreement))?',
            r'(?:either\s+party\s+may|party\s+may\s+terminat)',
            r'(?:notice\s+period|written\s+notice|days?\s+notice)',
            r'(?:without\s+cause|for\s+cause|material\s+breach)',
        ],
        "liability": [
            r'(?:liabilit(?:y|ies)|liable|indemnif(?:y|ication|ied|ying)|hold\s+harmless)',
            r'(?:limit(?:ed)?\s+of\s+liability|cap\s+on\s+liability|aggregate\s+liability)',
            r'(?:consequential|incidental|indirect|special|punitive)\s+damages',
            r'(?:total\s+liability|maximum\s+liability|shall\s+not\s+exceed)',
        ],
        "intellectual_property": [
            r'(?:intellectual\s+property|ip|patent|copyright|trademark|trade\s+secret)',
            r'(?:work\s+for\s+hire|workmade|assignment\s+of\s+rights)',
            r'(?:ownership|retain(?:ed)?|ownership\s+of)',
            r'(?:license(?:d|ing)?|sublicense|royalt(?:y|ies))',
        ],
        "confidentiality": [
            r'(?:confidential|non-disclosure|nda|proprietary|secret)',
            r'(?:shall\s+not\s+disclose|maintain\s+confidentiality|keep\s+confidential)',
            r'(?:disclosure\s+restrictions|confidential\s+information)',
            r'(?:surviv(?:e|es|ing)|obligation\s+surviv)',
        ],
        "payment": [
            r'(?:payment\s+terms?|compensation|fee|invoice|billing)',
            r'(?:net\s+\d+|due\s+(?:upon|within|on)\s+(?:receipt|\d+\s+days?))',
            r'(?:late\s+fee|penalt(?:y|ies)|interest\s+on\s+late)',
            r'(?:currency|usd|eur|gbp|\$|â‚¬|Â£)',
        ],
        "renewal": [
            r'(?:auto(?:matic(?:ally)?)?[\s-]*renew|renew(?:al|ed|ing)?)',
            r'(?:term\s+of\s+(?:this\s+)?(?:agreement|contract)|initial\s+term)',
            r'(?:successive\s+terms?|evergreen|perpetual)',
            r'(?:opt(?:ion)?[\s-]*(?:to|for)\s+renew|renewal\s+period)',
        ],
        "dispute": [
            r'(?:arbitrat(?:e|ion|or|ing)|mediat(?:e|ion|or|ing))',
            r'(?:jurisdiction|governing\s+law|choice\s+of\s+law|applicable\s+law)',
            r'(?:venue|forum|court|tribunal|dispute\s+resolution)',
            r'(?:class\s+action|waiver\s+of|jury\s+trial)',
        ],
        "warranty": [
            r'(?:warrant(?:y|ies|ed|ing)?|represent(?:ation|s)?)',
            r'(?:as[\s-]*is|merchantability|fitness\s+for)',
            r'(?:disclaim(?:er)?|without\s+warranty)',
        ],
        "indemnification": [
            r'(?:indemnif(?:y|ication|ied|ying)|defend|hold\s+harmless)',
            r'(?:claims|losses|damages|costs|expenses)\s+(?:arising|resulting|from)',
        ],
    }

    RISK_PATTERNS = {
        "unlimited_liability": [
            r'unlimited\s+liabilit',
            r'liable\s+(?:for\s+)?all',
            r'total\s+liabilit(?:y|ies)\s+shall\s+(?:not\s+be\s+)?limit',
            r'no\s+limit(?:ation)?\s+(?:of\s+)?liabilit',
        ],
        "auto_renewal": [
            r'auto(?:matic(?:ally)?)?[\s-]*renew',
            r'evergreen',
            r'successive\s+terms?\s+of\s+\d+',
        ],
        "short_payment": [
            r'net\s+([1-9]|1[0-4])\b',
            r'payable\s+(?:upon\s+receipt|within\s+(?:[1-9]|1[0-4])\s+days?)',
        ],
        "no_termination": None,
        "excessive_penalty": [
            r'(?:penalt(?:y|ies)|fee)\s+(?:of\s+)?(?:more\s+than\s+)?\d+%',
            r'(?:liquidated\s+damages)\s+(?:of\s+)?(?:more\s+than\s+)?\d+%',
        ],
        "unilateral_amendment": [
            r'(?:may|can)\s+(?:amend|modify|change)\s+(?:this|the)\s+(?:agreement|contract)\s+(?:at\s+)?(?:any\s+)?time',
            r'right\s+to\s+amend\s+(?:at\s+)?sole\s+discretion',
        ],
        "non_compete": [
            r'non[\s-]*compete',
            r'shall\s+not\s+(?:engage|compete|work)\s+(?:in|for)',
            r'restraint\s+of\s+trade',
        ],
        "ip_assignment": [
            r'(?:all|any)\s+(?:work|invention|ip|intellectual\s+property)\s+(?:shall\s+)?(?:be\s+)?assign',
            r'work[\s-]*for[\s-]*hire',
            r'assign(?:ed|ment)?\s+(?:to|of)\s+(?:all\s+)?(?:right|ip|invention)',
        ],
    }

    RISK_WEIGHTS = {
        "unlimited_liability": 25,
        "auto_renewal": 15,
        "short_payment": 10,
        "no_termination": 20,
        "excessive_penalty": 15,
        "unilateral_amendment": 15,
        "non_compete": 10,
        "ip_assignment": 10,
    }

    CLAUSE_WEIGHTS = {
        "termination": 1.0,
        "liability": 1.5,
        "intellectual_property": 1.2,
        "confidentiality": 1.0,
        "payment": 1.0,
        "renewal": 0.8,
        "dispute": 0.8,
        "warranty": 0.7,
        "indemnification": 0.9,
    }

    def analyze(self, contract_text: str) -> dict:
        text_lower = contract_text.lower()

        clauses = self._extract_clauses(text_lower)
        risk_flags = self._detect_risks(text_lower)
        risk_score = self._compute_risk_score(risk_flags, clauses)
        risk_level = self._risk_level(risk_score)
        key_terms = self._extract_key_terms(contract_text)
        obligations = self._extract_obligations(text_lower)
        summary = self._generate_summary(clauses, risk_flags, risk_level)

        return {
            "risk_level": risk_level,
            "risk_score": round(risk_score, 1),
            "risk_flags": risk_flags,
            "clauses": clauses,
            "key_terms": key_terms,
            "obligations": obligations,
            "summary": summary,
        }

    def _extract_clauses(self, text: str) -> dict:
        clauses = {}
        for clause_type, patterns in self.CLAUSE_PATTERNS.items():
            found = []
            for pattern in patterns:
                matches = re.findall(pattern, text, re.IGNORECASE)
                found.extend(matches)
            unique = list(dict.fromkeys(m.strip() for m in found if len(m.strip()) > 3))[:5]
            if unique:
                clauses[clause_type] = unique
        return clauses

    def _detect_risks(self, text: str) -> list:
        flags = []
        for risk_type, patterns in self.RISK_PATTERNS.items():
            if patterns is None:
                continue
            for pattern in patterns:
                if re.search(pattern, text, re.IGNORECASE):
                    label = risk_type.replace("_", " ").title()
                    if label not in flags:
                        flags.append(label)
                    break
        clause_types_found = set()
        for clause_type, patterns in self.CLAUSE_PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, text, re.IGNORECASE):
                    clause_types_found.add(clause_type)
                    break
        if "termination" not in clause_types_found:
            if "No Termination Clause" not in flags:
                flags.append("No Termination Clause")
        return flags

    def _compute_risk_score(self, risk_flags: list, clauses: dict) -> float:
        score = 0.0
        for flag in risk_flags:
            key = flag.lower().replace(" ", "_")
            score += self.RISK_WEIGHTS.get(key, 10)
        missing_weight = 0
        critical_clauses = {"termination", "liability", "payment"}
        for clause in critical_clauses:
            if clause not in clauses:
                missing_weight += 5
        score += missing_weight
        return min(100.0, max(0.0, score))

    def _risk_level(self, score: float) -> str:
        if score >= 70:
            return "high"
        if score >= 40:
            return "medium"
        if score >= 15:
            return "low"
        return "minimal"

    def _extract_key_terms(self, text: str) -> dict:
        terms = {}
        dates = re.findall(
            r'\b(?:january|february|march|april|may|june|july|august|september|october|november|december)'
            r'\s+\d{1,2},?\s+\d{4}\b',
            text, re.IGNORECASE
        )
        iso_dates = re.findall(r'\b\d{4}-\d{2}-\d{2}\b', text)
        us_dates = re.findall(r'\b\d{1,2}/\d{1,2}/\d{2,4}\b', text)
        terms["dates"] = list(dict.fromkeys(dates + iso_dates + us_dates))[:10]

        amounts = re.findall(r'(?:\$|â‚¬|Â£)\s*[\d,]+(?:\.\d{2})?(?:\s*(?:million|billion|k|m|bn))?', text, re.IGNORECASE)
        plain_amounts = re.findall(r'\b[\d,]+(?:\.\d{2})?\s*(?:USD|EUR|GBP|dollars?|euros?|pounds?)\b', text, re.IGNORECASE)
        terms["monetary_amounts"] = list(dict.fromkeys(amounts + plain_amounts))[:10]

        durations = re.findall(r'\b\d+\s*(?:days?|weeks?|months?|years?)\b', text, re.IGNORECASE)
        terms["durations"] = list(dict.fromkeys(durations))[:10]

        percentages = re.findall(r'\b\d+(?:\.\d+)?%\b', text)
        terms["percentages"] = list(dict.fromkeys(percentages))[:10]

        return terms

    def _extract_obligations(self, text: str) -> dict:
        obligations = {"party_a": [], "party_b": []}
        shall_patterns = [
            r'(?:shall|must|agrees?\s+to|required\s+to|obligated\s+to|responsible\s+for)\s+(.{20,100}?)(?:\.|;|,)',
        ]
        for pattern in shall_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for i, match in enumerate(matches):
                clean = re.sub(r'\s+', ' ', match).strip()
                if len(clean) > 15:
                    if i % 2 == 0:
                        obligations["party_a"].append(clean)
                    else:
                        obligations["party_b"].append(clean)
        obligations["party_a"] = obligations["party_a"][:8]
        obligations["party_b"] = obligations["party_b"][:8]
        return obligations

    def _generate_summary(self, clauses: dict, risk_flags: list, risk_level: str) -> str:
        clause_count = sum(len(v) for v in clauses.values())
        clause_names = list(clauses.keys())

        parts = [f"This contract contains {clause_count} identified clause(s) across {len(clause_names)} categories: {', '.join(clause_names)}."]

        if risk_flags:
            parts.append(f"Risk assessment: {risk_level.upper()} risk. Flagged issues: {'; '.join(risk_flags[:5])}.")
        else:
            parts.append("No major risk patterns detected.")

        missing = [c for c in ["termination", "liability", "payment"] if c not in clauses]
        if missing:
            parts.append(f"Notable omissions: {', '.join(missing)}.")

        return " ".join(parts)


if __name__ == "__main__":
    agent = ContractAnalyzerAgent()
    print(agent.analyze(
        "Vendor contract with unlimited liability and auto-renewal clause. "
        "Payment net 30. Confidentiality obligations survive termination. "
        "Governing law: State of California. No termination clause specified."
    ))
