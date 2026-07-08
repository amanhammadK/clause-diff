import { ContractAnalyzerServer } from "../src/mcpServer.js";

describe("ContractAnalyzerServer", () => {
    let serverInstance;

    beforeEach(() => {
        serverInstance = new ContractAnalyzerServer();
    });

    it("should initialize server", () => {
        expect(serverInstance.getServer()).toBeDefined();
    });
});
