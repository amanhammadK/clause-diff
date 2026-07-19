import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { z } from "zod";
import { run } from "./agent.js";

export const server = new Server(
  { name: "contract-analyzer-agent", version: "1.0.0" },
  { capabilities: { tools: {} } }
);

server.setRequestHandler("list_tools", async () => ({
  tools: [
    {
      name: "analyze_contract",
      description: "Analyze a contract and surface risky clauses and key terms",
      inputSchema: {
        type: "object",
        properties: {
          text: { type: "string", description: "Contract text" },
          jurisdiction: { type: "string", description: "Governing law jurisdiction" },
        },
        required: ["text"],
      },
    },
  ],
}));

server.setRequestHandler("call_tool", async (request) => {
  const { name, arguments: args } = request.params;
  if (name === "analyze_contract") {
    const result = await run(args);
    return { content: [{ type: "text", text: JSON.stringify(result, null, 2) }] };
  }
  throw new Error("Unknown tool");
});
