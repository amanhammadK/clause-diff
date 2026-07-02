class ContractAnalyzerAgent:
    def analyze(self, contract_text: str) -> dict:
        return {
            "risk_level": "High",
            "flags": ["Indemnity clause missing", "Auto-renewal enabled"],
            "summary": "This contract heavily favors the vendor."
        }

if __name__ == "__main__":
    agent = ContractAnalyzerAgent()
    print(agent.analyze("Vendor contract terms..."))
