import { NextResponse } from "next/server";
import { withAIProvenance } from "@/lib/middleware";

interface LabelRequestBody {
  content?: string;
  modelName?: string;
  provider?: string;
}

async function baseHandler(request: Request): Promise<Response> {
  const payload = (await request.json()) as LabelRequestBody;
  return NextResponse.json({
    text: payload.content ?? "",
    generatedBy: payload.modelName ?? "gemini-2.5-pro",
  });
}

export const POST = withAIProvenance(baseHandler, {
  modelName: "gemini-2.5-pro",
  provider: "google",
  language: "id",
  mode: "dual",
  secret: process.env.AI_PROVENANCE_SECRET ?? "",
});
